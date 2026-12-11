#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从构建出的 IPA 生成 / 增量更新 AltStore-SideStore (AltSource) 的 apps.json。

设计要点
--------
1. 所有「事实」都从 IPA 里的 Info.plist 读，不从命令行猜 —— 这样 apps.json 里的
   version / buildVersion / minOSVersion 永远和用户手机上真正装到的包一致。
2. version 与 IPA 不一致时默认直接失败（--allow-version-mismatch 可放行），
   用来拦住「CI 里 MARKETING_VERSION 没注入、每次都是 0.0.1」这类会让
   SideStore 永远收不到更新的坑。
3. 增量合并：读入已有的 apps.json，按 (version, buildVersion) 去重后把新版本
   插到最前面，历史版本按 --max-versions 截断，重复跑同一次构建是幂等的。
4. 纯标准库（zipfile / plistlib / hashlib），Linux runner 上 python3 直接跑。

用法
----
python3 scripts/gen_altsource.py \
    --ipa build/VoidLink-2026.12.10-abcdef1.ipa \
    --download-url https://github.com/OWNER/REPO/releases/download/TAG/NAME.ipa \
    --out-dir out-altsource \
    --config altstore/source-config.json \
    --merge-existing existing-apps.json \
    --notes-file CHANGELOG.md
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import plistlib
import sys
import zipfile
from typing import Any, Dict, List, Optional, Tuple


# LSApplicationCategoryType -> AltSource category
CATEGORY_MAP = {
    "public.app-category.games": "games",
    "public.app-category.action-games": "games",
    "public.app-category.utilities": "utilities",
    "public.app-category.productivity": "productivity",
    "public.app-category.developer-tools": "developer",
    "public.app-category.entertainment": "entertainment",
    "public.app-category.education": "education",
    "public.app-category.graphics-design": "graphics-design",
    "public.app-category.medical": "healthcare-fitness",
    "public.app-category.photo-video": "photo-video",
    "public.app-category.music": "music",
    "public.app-category.social-networking": "social",
    "public.app-category.news": "news",
    "public.app-category.lifestyle": "lifestyle",
    "public.app-category.travel": "travel",
    "public.app-category.navigation": "navigation",
    "public.app-category.reference": "reference",
    "public.app-category.finance": "finance",
    "public.app-category.shopping": "shopping",
    "public.app-category.sports": "sports",
    "public.app-category.weather": "weather",
    "public.app-category.business": "business",
}


def log(msg: str) -> None:
    print(f"[altsource] {msg}", flush=True)


def die(msg: str) -> None:
    print(f"[altsource] ERROR: {msg}", file=sys.stderr, flush=True)
    raise SystemExit(2)


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def find_app_root(names: List[str]) -> str:
    """IPA 里主 app 的目录（Payload/Foo.app），排除 PlugIns / Frameworks 里的扩展。"""
    candidates = set()
    for n in names:
        parts = n.split("/")
        if len(parts) > 2 and parts[0] == "Payload" and parts[1].endswith(".app"):
            candidates.add("/".join(parts[:2]))
    if not candidates:
        die("IPA 内没有 Payload/*.app 目录，不是合法 IPA")
    # 理论只有一个；多个时取路径最短的
    return sorted(candidates, key=len)[0]


def read_info_plist(zf: zipfile.ZipFile, app_root: str) -> Dict[str, Any]:
    name = f"{app_root}/Info.plist"
    try:
        raw = zf.read(name)
    except KeyError:
        die(f"IPA 内缺少 {name}")
    try:
        return plistlib.loads(raw)
    except Exception as exc:  # noqa: BLE001
        die(f"解析 {name} 失败: {exc}")


def pick_icon(zf: zipfile.ZipFile, app_root: str) -> Optional[bytes]:
    """挑出体积最大的一张 AppIcon*.png 当源图标。"""
    best: Optional[Tuple[int, str]] = None
    for info in zf.infolist():
        base = info.filename
        if not base.startswith(app_root + "/"):
            continue
        rel = base[len(app_root) + 1:]
        if "/" in rel:
            continue
        low = rel.lower()
        if low.startswith("appicon") and low.endswith(".png"):
            if best is None or info.file_size > best[0]:
                best = (info.file_size, base)
    if best is None:
        return None
    return zf.read(best[1])


def normalize_date(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        if value.endswith("Z"):
            parsed = dt.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        else:
            parsed = dt.datetime.fromisoformat(value)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=dt.timezone.utc)
            parsed = parsed.astimezone(dt.timezone.utc)
    except ValueError:
        log(f"date 解析失败，按当前时间处理: {value}")
        parsed = dt.datetime.now(dt.timezone.utc)
    return parsed.strftime("%Y-%m-%dT%H:%M:%SZ")


def collect_privacy(plist: Dict[str, Any]) -> Dict[str, str]:
    privacy: Dict[str, str] = {}
    for key, val in plist.items():
        if not isinstance(key, str):
            continue
        if key.startswith("NS") and key.endswith("UsageDescription") and isinstance(val, str):
            privacy[key] = val
    return dict(sorted(privacy.items()))


def load_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate AltSource apps.json from an IPA")
    ap.add_argument("--ipa", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--download-url", required=True)
    ap.add_argument("--config", default=None, help="source-config.json（源级元数据 + app 覆盖项）")
    ap.add_argument("--merge-existing", default=None, help="已有的 apps.json，用于保留历史版本")
    ap.add_argument("--notes-file", default=None, help="本版本 changelog（markdown）")
    ap.add_argument("--version", default=None, help="期望的 CFBundleShortVersionString，用于校验")
    ap.add_argument("--build-version", default=None, help="期望的 CFBundleVersion，用于校验")
    ap.add_argument("--date", default=None)
    ap.add_argument("--max-versions", type=int, default=20)
    ap.add_argument("--allow-version-mismatch", action="store_true")
    ap.add_argument("--print-only", action="store_true")
    args = ap.parse_args()

    if not os.path.isfile(args.ipa):
        die(f"找不到 IPA: {args.ipa}")

    with zipfile.ZipFile(args.ipa) as zf:
        app_root = find_app_root(zf.namelist())
        plist = read_info_plist(zf, app_root)
        icon_bytes = pick_icon(zf, app_root)
        app_name = os.path.basename(app_root)[:-4]
    log(f"主 app: {app_root}")

    bundle_id = plist.get("CFBundleIdentifier")
    if not bundle_id:
        die("Info.plist 缺少 CFBundleIdentifier")

    app_version = str(plist.get("CFBundleShortVersionString") or "").strip()
    build_version = str(plist.get("CFBundleVersion") or "").strip()
    if not app_version:
        die("Info.plist 缺少 CFBundleShortVersionString")
    if not build_version:
        die("Info.plist 缺少 CFBundleVersion")

    log(f"bundleIdentifier = {bundle_id}")
    log(f"version = {app_version} / buildVersion = {build_version}")

    # --- 版本一致性护栏 ---------------------------------------------------
    mismatches = []
    if args.version and args.version != app_version:
        mismatches.append(f"--version={args.version} != IPA {app_version}")
    if args.build_version and args.build_version != build_version:
        mismatches.append(f"--build-version={args.build_version} != IPA {build_version}")
    if mismatches:
        msg = "; ".join(mismatches)
        if args.allow_version_mismatch:
            log(f"WARNING 版本不一致（已放行）: {msg}")
        else:
            die(
                "版本不一致: " + msg + "\n"
                "  这通常意味着构建时没有把版本号注入 Xcode，"
                "SideStore 会因此永远收不到更新。\n"
                "  修法: xcodebuild ... MARKETING_VERSION=<ver> CURRENT_PROJECT_VERSION=<build>；"
                "确认无误可用 --allow-version-mismatch 放行。"
            )

    # --- 源级配置 ---------------------------------------------------------
    config: Dict[str, Any] = {}
    if args.config:
        if not os.path.isfile(args.config):
            die(f"找不到配置文件: {args.config}")
        config = load_json(args.config)

    source_meta = config.get("source", {})
    app_overrides = (config.get("appOverrides") or {}).get(bundle_id, {})
    templates = config.get("templates", {})

    min_os = (
        plist.get("MinimumOSVersion")
        or plist.get("LSMinimumSystemVersion")
        or app_overrides.get("minOSVersion")
    )
    category = app_overrides.get("category") or CATEGORY_MAP.get(
        str(plist.get("LSApplicationCategoryType", "")), "other"
    )

    notes = ""
    if args.notes_file and os.path.isfile(args.notes_file):
        with open(args.notes_file, "r", encoding="utf-8") as f:
            notes = f.read().strip()

    display_version = args.version or app_version

    def render(text: str, **extra: Any) -> str:
        ctx = {
            "version": display_version,
            "buildVersion": build_version,
            "bundleIdentifier": bundle_id,
            "appName": app_name,
            "date": normalize_date(args.date or ""),
            "minOSVersion": min_os or "",
        }
        ctx.update(extra)
        try:
            return text.format(**ctx)
        except (KeyError, IndexError):
            return text

    description = app_overrides.get("localizedDescription")
    if description is None:
        description = templates.get(
            "localizedDescription", "{description}"
        ).format(description=source_meta.get("description", ""), **{
            "bundleIdentifier": bundle_id, "appName": app_name,
        })

    version_entry: Dict[str, Any] = {
        "version": app_version,
        "buildVersion": build_version,
        "date": normalize_date(args.date or ""),
        "localizedDescription": notes or f"{app_name} {app_version} ({build_version})",
        "downloadURL": args.download_url,
        "size": os.path.getsize(args.ipa),
        "sha256": sha256_file(args.ipa),
    }
    if min_os:
        version_entry["minOSVersion"] = str(min_os)

    # --- 读旧源，合并历史版本 ---------------------------------------------
    existing_app: Optional[Dict[str, Any]] = None
    if args.merge_existing and os.path.isfile(args.merge_existing):
        try:
            old = load_json(args.merge_existing)
            for app in old.get("apps", []):
                if app.get("bundleIdentifier") == bundle_id:
                    existing_app = app
                    break
            log(f"已读入历史源: {args.merge_existing}")
        except Exception as exc:  # noqa: BLE001
            log(f"历史源读取失败，忽略: {exc}")

    versions: List[Dict[str, Any]] = []
    if existing_app:
        for v in existing_app.get("versions", []):
            if not isinstance(v, dict):
                continue
            if (v.get("version") == version_entry["version"]
                    and str(v.get("buildVersion")) == version_entry["buildVersion"]):
                log("该版本已存在，用新信息覆盖")
                continue
            versions.append(v)
    versions.insert(0, version_entry)
    versions = versions[: max(1, args.max_versions)]

    app_entry: Dict[str, Any] = {
        "name": app_overrides.get("name") or plist.get("CFBundleDisplayName") or app_name,
        "bundleIdentifier": bundle_id,
        "developerName": app_overrides.get("developerName")
        or source_meta.get("developerName", "Unknown"),
        "subtitle": app_overrides.get("subtitle", ""),
        "localizedDescription": render(description),
        "iconURL": app_overrides.get("iconURL", source_meta.get("iconURL", "")),
        "tintColor": app_overrides.get("tintColor", source_meta.get("tintColor", "#8E8E93")),
        "category": category,
        "screenshots": app_overrides.get("screenshots", []),
        "appPermissions": {
            "entitlements": app_overrides.get("entitlements", []),
            "privacy": collect_privacy(plist),
        },
        # 旧版 AltStore 字段，与最新版本保持一致
        "version": version_entry["version"],
        "buildVersion": version_entry["buildVersion"],
        "versionDate": version_entry["date"],
        "versionDescription": version_entry["localizedDescription"],
        "downloadURL": version_entry["downloadURL"],
        "size": version_entry["size"],
        "versions": versions,
    }

    source: Dict[str, Any] = {
        "name": source_meta.get("name", "My Source"),
        "identifier": source_meta.get("identifier", "com.example.source"),
        "subtitle": source_meta.get("subtitle", ""),
        "description": source_meta.get("description", ""),
        "iconURL": source_meta.get("iconURL", ""),
        "website": source_meta.get("website", ""),
        "tintColor": source_meta.get("tintColor", "#8E8E93"),
        "featuredApps": source_meta.get("featuredApps", [bundle_id]),
        "apps": [app_entry],
        "news": source_meta.get("news", []),
    }
    for opt in ("headerURL", "patreonURL", "userInfo"):
        if source_meta.get(opt):
            source[opt] = source_meta[opt]

    if args.print_only:
        print(json.dumps(source, ensure_ascii=False, indent=2))
        return 0

    os.makedirs(args.out_dir, exist_ok=True)
    apps_path = os.path.join(args.out_dir, "apps.json")
    with open(apps_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(source, f, ensure_ascii=False, indent=2)
        f.write("\n")
    log(f"写入 {apps_path}")

    if icon_bytes:
        icon_path = os.path.join(args.out_dir, "icon.png")
        with open(icon_path, "wb") as f:
            f.write(icon_bytes)
        log(f"写入 {icon_path} ({len(icon_bytes)} bytes)")
    else:
        log("IPA 里没有 AppIcon*.png（可能只放在 Assets.car），iconURL 沿用配置")

    log(f"共 {len(versions)} 个版本，最新 {version_entry['version']} ({version_entry['buildVersion']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
