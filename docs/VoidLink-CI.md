# VoidLink 自动构建 + SideStore 源

上游：[`The-Fried-Fish/VoidLink-previously-moonlight-zwm`](https://github.com/The-Fried-Fish/VoidLink-previously-moonlight-zwm) `Integration` 分支
本仓库：每次上游有新提交 → 自动构建未签名 IPA → 发 release → 更新 SideStore 软件源

> 评审结论、问题清单与改动理由见 [REVIEW.md](REVIEW.md)。

---

## 软件源地址

```
https://raw.githubusercontent.com/YimingZhanshen/VoidLink_YMZS_Auto_Build/altstore/apps.json
```

SideStore：`Sources` → 右上角 `+` → 粘贴地址。
AltStore：`Browse` → `Sources` → `+` → 粘贴地址。

源由 CI 自动维护：每次构建成功后，`altstore` 分支上的 `apps.json` 会新增一条版本记录，
历史版本保留最近 20 个。

---

## 文件说明

| 文件 | 作用 |
|---|---|
| `.github/workflows/build.yml` | 同步上游 → 构建 → 发 release → 更新源（5 个 job） |
| `scripts/gen_altsource.py` | 从 IPA 提取真实元数据生成 `apps.json`（版本一致性护栏 + 增量合并） |
| `altstore/source-config.json` | 源外观与文案，改这里不用动脚本 |
| `scripts/make_test_ipa.py` | 本地造假 IPA，验证生成器（不依赖 macOS） |
| `scripts/Info.plist` | 测试夹具用的 Info.plist 原文 |

---

## 版本号规则

| 位置 | 形态 | 例 | 说明 |
|---|---|---|---|
| IPA `CFBundleShortVersionString` | 纯数字点分 | `2026.12.11` | AltStore 按语义化版本比较，**不能带 `-sha`** |
| IPA `CFBundleVersion` | 整数 | `104` | 取 `github.run_number`，单调递增 |
| git tag / release 标题 | 可读 | `2026.12.11-3b75da5` | 只给人看，不参与比较 |
| IPA 文件名 | `VoidLink-<ver>-<build>.ipa` | `VoidLink-2026.12.11-104.ipa` | 无重名 |

构建后会回读归档产物的 `Info.plist` 断言两个版本号，不一致直接 fail ——
防止"以为注入了其实没生效"这种会让源永久失效的静默故障。

> 首次落地前，工程里是 `MARKETING_VERSION = 0.0.1` / `CURRENT_PROJECT_VERSION = x`，
> 所有历史 IPA 的版本号都相同，这会让 SideStore 永远判定"已是最新"。
> 现在这个问题已在构建阶段修掉。

---

## 手动触发选项

| 输入 | 作用 |
|---|---|
| `force_build` | 即使上游没新提交也构建（首次迁移时用） |
| `version_override` | 指定版本号，只允许数字与点 |
| `clean_cache` | 不用 DerivedData 缓存，全量重建 |
| `skip_altsource` | 只出 IPA，不更新软件源 |

---

## 本地自测

```bash
python3 scripts/make_test_ipa.py
python3 scripts/gen_altsource.py \
  --ipa scripts/fixture/VoidLink-2026.12.10-abcdef1.ipa \
  --out-dir out \
  --download-url https://example.com/x.ipa \
  --config altstore/source-config.json \
  --version 2026.12.10.412 --build-version 412
```

第三条命令把 `--version` 改成 `0.0.1` 会以 exit 2 失败——那就是版本护栏在工作。

---

## 签名说明

IPA 未签名（`CODE_SIGNING_ALLOWED=NO`）。SideStore / AltStore 会用你自己的证书重签后安装，
bundle id 保持 `com.voidlink.tf.iOS` 不变，因此能原地覆盖升级。
上游 Debug 配置的 `com.voidlink.tf.debug10.iOS` 是另一个独立 App，两者可共存。
