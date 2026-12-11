# VoidLink 自动构建 CI 评审 + SideStore (AltSource) 源方案

评审对象：`YimingZhanshen/VoidLink_YMZS_Auto_Build` @ 默认分支 `Integration`（2026-12-11 取全量数据）
上游：`The-Fried-Fish/VoidLink-previously-moonlight-zwm` @ `Integration`
现有工作流：`.github/workflows/build.yml`（344 行）

---

## 0. 一句话结论

**CI 本身能跑（最近 15 次全部 success），但它构建出的 IPA 版本号永远是 `0.0.1` / build `"x"`——这是 SideStore 源的致命伤**：
AltStore/SideStore 靠 `CFBundleShortVersionString` + `CFBundleVersion` 判断"有没有新版本"，
版本号不变 → 用户永远收不到更新提示，源做得再漂亮也没用。

所以两件事必须一起做：**先修版本号注入，再接 AltSource**。

---

## 1. P0 —— 阻断级问题

### 1.1 构建时从不注入版本号，IPA 恒定 `0.0.1 / "x"`

**证据链**

`.github/workflows/build.yml:237-248` 的 `xcodebuild` 调用：

```yaml
xcodebuild -scheme "${SCHEME}" -sdk iphoneos -configuration "${BUILD_CONFIGURATION}" \
  -derivedDataPath "${DERIVED_DATA}" archive -archivePath ... \
  CODE_SIGN_IDENTITY="" CODE_SIGNING_REQUIRED="NO" CODE_SIGN_ENTITLEMENTS="" ...
```

没有任何 `MARKETING_VERSION=` / `CURRENT_PROJECT_VERSION=`。

工程里的字面值（`VoidLink.xcodeproj/project.pbxproj`）：
| 行 | 设置 | 值 |
|---|---|---|
| 2432 | `MARKETING_VERSION` | `0.0.1` |
| 2385 | `CURRENT_PROJECT_VERSION` | `x`（就是字母 x，不是变量占位） |
| 2435 | `PRODUCT_BUNDLE_IDENTIFIER` | `com.voidlink.tf.iOS`（Release 配置） |

**影响**

- 5 个 release（`2026.11.12` ~ `2026.12.05`）的 IPA 内部版本号全部相同；
- 你 workflow 里辛苦生成的 `2026.12.05-e22376c` 只活在 **tag / release 标题 / 文件名**里，
  用户装的 App 里完全没有这个信息；
- SideStore 拉源后判定"已是最新"→ 永远不提示更新；
- 更隐蔽的坑：AltStore **覆盖安装**时如果 `CFBundleVersion` 相同，iOS 可能直接拒绝或行为异常。

**修法（已在新工作流实现）**

```bash
DATE=$(TZ='Asia/Shanghai' date +%Y.%m.%d)      # 2026.12.11
xcodebuild ... archive \
  MARKETING_VERSION="${DATE}" \
  CURRENT_PROJECT_VERSION="${GITHUB_RUN_NUMBER}"
```

归档后再回读断言，防止"以为注入了其实没生效"：

```bash
PlistBuddy -c "Print :CFBundleShortVersionString" build/.../VoidLink.app/Info.plist
```

### 1.2 版本号必须是「纯数字点分」，不能带 `-e22376c`

`2026.12.05-e22376c` 这种版本号：AltStore 的 `Version` 是语义化版本解析，
带 `-` 后缀会被当成 pre-release 或直接解析失败，比较顺序会乱（`-` 之后按字符串比，`d` > `b`）。

- **tag / release 标题**：保持可读，可以继续叫 `2026.12.11-abcdef1`
- **IPA 里的 `CFBundleShortVersionString`**：只能 `2026.12.11`
- **唯一性**由 `CFBundleVersion = run_number` 保证（单调递增的整数）

新工作流把这三者解耦了。

### 1.3 你的示例 JSON 里 bundle id 与 Release 构建不符

你贴的模板写的是 `com.voidlink.tf.debug10.iOS`，那是 **Debug** 配置的 bundle id
（`project.pbxproj:2362`）。当前 CI 用 `BUILD_CONFIGURATION: 'Release'`，产物是
**`com.voidlink.tf.iOS`**（`project.pbxproj:2435`）。

源里的 `bundleIdentifier` 必须和手机上已安装 App 的 bundle id **完全一致**，
否则 SideStore 会当成一个新 App 重新装一份（而且可能因描述文件冲突失败）。

生成器是直接从 IPA 的 `Info.plist` 读 bundle id 的，所以自动正确；
但你手动改配置时别把它改成 debug 那个。

---

## 2. P1 —— 正确性 / 健壮性

| # | 位置 | 问题 | 后果 | 修法 |
|---|---|---|---|---|
| 2.1 | `build.yml:111` | `git tag --points-at HEAD` 匹配**任意** tag | 你在 HEAD 上打个备份 tag，整轮构建被静默跳过，且看到的是绿色 ✓ | 限定 `--list '[0-9]*'` |
| 2.2 | `build.yml:330-342` | `generate_release_notes: true` 与 `body_path` 同时给 | GitHub 忽略前者，白设一个字段（不报错，纯误导） | 删掉 |
| 2.3 | 全文 | sync 失败 / 构建失败**零通知** | 上游改名、合并冲突、SDK 不达标时，只有你某天想起来看 Actions 才知道 | 新增 `notify` job，失败自动开 issue 并追加评论 |
| 2.4 | `build.yml:76` | 直接 `git remote add upstream` + `fetch` | 上游一旦改名/转私有（`The-Fried-Fish/...` 这种带长历史改名的仓库风险不低），报错信息是裸的 git 错误 | 先 `git ls-remote --exit-code` 探活，失败给明确 `::error::` |
| 2.5 | `build.yml:130` | `git push` 无重试 | 若你同时手动在网页上改文件，push 被拒 → 整轮失败 | 加 rebase + 3 次退避重试（已实现） |
| 2.6 | `build.yml:5-7` | 注释已指出「60 天无提交 cron 被禁用」但无对策 | 上游静默 60 天 → 你的自动构建永久停摆，且不会有任何提示 | 见 §6 保活建议 |
| 2.7 | `build.yml:332` | tag 名 = 日期+sha，同一天同一 commit 强推会撞 | 已有 `.${RUN_NUMBER}` 兜底，保留即可 | — |

补充一个**当前逻辑其实是对的、但值得写清楚**的点：
`build.yml:139-142` 用 `has_changes || already_released == 'false'` 决定是否构建，
配合 `release` 里 `target_commitish: head_sha` 打 tag，
形成"发布成功才打 tag → 下次跳过；发布失败无 tag → 下次自动重试"的闭环。
这个设计很好，别改。

---

## 3. P2 —— 性能 / 成本

### 3.1 sync job 全量克隆 279 MB 的仓库树

`build.yml:67` `fetch-depth: 0` 拉完整历史，仓库本身 `size` 294 MB（含 `libs/FFmpeg`、
`libs/SDL2`、`libs/opus` 静态库和整个 `moonlight-common`、`third_party/imgui`）。

试过 `filter: blob:none`（partial clone），**已放弃**：

- `actions/checkout` 无论如何都要把工作树的 blob 全拉下来，收益很小；
- partial clone 只把 `origin` 设为 promisor，而同步要 merge **另一个 remote**
  （`upstream`）的提交，存在 blob 延迟拉取失败的风险。

所以维持 `fetch-depth: 0`，在注释里写清原因，避免以后又有人"顺手优化"。

### 3.2 DerivedData 缓存可能吃掉整个 10 GB 配额

`build.yml:191-200`：`path: build/DerivedData`，key 含 `head_sha`。

- 精确命中只在"同一 commit 重跑"时发生（重试场景，有价值）；
- `restore-keys` 会回退到**上一个 commit** 的 DerivedData——Xcode 对源码变更处理没问题，
  但跨 runner 恢复时偶发 `unable to build module`/索引陈旧；
- 一个含 FFmpeg+SDL2+opus 的 iOS DerivedData 通常 1.5–3 GB，几次就是 6–9 GB，
  而 GitHub 的 10 GB 缓存是**整个仓库**共享。

**建议**：保留（重试提速明显），但出问题时用 `clean_cache=true` 手动绕过；
若你还有其他仓库也在用缓存，直接把它删了更省心。

### 3.3 `macos-latest` 会静默换代

`build.yml:164-171` 从 `/Applications/Xcode_*.app` 里挑最大版本。
macos runner 镜像里通常**只预装一个** Xcode，这段代码几乎恒等于"用默认 Xcode"；
真正的问题是 `macos-latest` 会随 GitHub 升级跳到新 macOS 大版本，
某天你的构建就突然挂了，且没有任何 commit 触发。

**改**：`runs-on: ${{ vars.MACOS_RUNNER || 'macos-latest' }}`，
需要时在 Settings → Variables 加 `MACOS_RUNNER=macos-26` 锁死，不用改代码。
（保留 SDK≥26 的硬检查作为兜底。）

### 3.4 没指定 `-project`

`build.yml:237` 只有 `-scheme`。根目录当前只有一个 `VoidLink.xcodeproj`，
但 `moonlight-common/` 下还有 `moonlight-common.xcodeproj`。
一旦哪天根目录多一个工程，`xcodebuild archive` 会因"多个工程"直接失败。

**改**：显式 `-project VoidLink.xcodeproj`，并把 `-sdk iphoneos` 换成更现代的
`-destination 'generic/platform=iOS'`。

### 3.5 第三方 action 未 pin SHA —— 已修

原文自己写了注释"建议固定到 commit SHA"，然后没做。
`softprops/action-gh-release@v2` 被供应链投毒的话，你的 release 就是投毒载体。

**已做**：全部 action 固定到 40 位 commit SHA，并同步升级到 node24 大版本
（原来跑的 v4/v7/v2 系列用的还是 node20，GitHub 已在告警弃用）：

| action | 原 | 现 | 用到的输入是否兼容 |
|---|---|---|---|
| `actions/checkout` | v4 | v7.0.1 | ✅ `ref` `fetch-depth` `submodules` `persist-credentials` 均保留 |
| `actions/cache` | v4 | v6.1.0 | ✅ `path` `key` `restore-keys` |
| `actions/upload-artifact` | v4 | v7.0.2 | ✅ `name` `path` `retention-days` `if-no-files-found` |
| `actions/download-artifact` | v4 | v8.0.2 | ✅ `name` `path` |
| `actions/github-script` | v7 | v9.0.0 | ✅ `script` |
| `softprops/action-gh-release` | v2 | v3.0.5 | ✅ `tag_name` `body_path` `target_commitish` `files` `fail_on_unmatched_files` |

升级前逐个拉了各 release 的 `action.yml` 核对输入名，确认没有改名/删除才动。

### 3.6 缺少 IPA 摘要

`apps.json` 的 `sha256` 字段很有用（SideStore 校验、你本地核对包是否一致），
但旧工作流没算哈希。**改**：打包后 `shasum -a 256`，写进 release note 和 apps.json。

---

## 4. P3 —— 可观测性

- 没有 `$GITHUB_STEP_SUMMARY`：跑完只看到一堆日志，版本/体积/哈希要翻。已加。
- `concurrency.group` 固定 `sync-and-build`：凌晨 cron 正在跑两小时时，你手动触发只能排队。
  已改成按 `event_name` 分组（定时与手动互不阻塞）。

---

## 5. AltSource（SideStore 源）方案

### 5.1 规范要点（对照 [`Kianuni/Erosion-CN/apps.json`](https://github.com/Kianuni/Erosion-CN/blob/main/apps.json) 实测）

源级字段：`name` `identifier` `subtitle` `description` `iconURL` `website` `tintColor`
`featuredApps` `apps` `news`（`identifier` 你贴的模板里漏了，实际上**必须有且在源内唯一**）。

App 级字段里最容易写错的三个：

| 字段 | 说明 | 怎么保证对 |
|---|---|---|
| `bundleIdentifier` | 必须与已安装 App 一致 | 从 IPA `Info.plist` 读 |
| `versions[].version` + `buildVersion` | 更新判断依据，且比较用**数值语义** | 从 IPA 读，且 CI 保证单调 |
| `versions[].size` | 文件字节数，错了安装会失败 | 从 IPA 实际大小取 |
| `appPermissions.privacy` | `NS*UsageDescription` 全量映射 | 从 IPA `Info.plist` 全量扫 |
| `minOSVersion` | 低于此版本的设备不显示更新 | 从 IPA `MinimumOSVersion` 读 |

**关键设计：这些字段一条都不许手写。** 手写必然和真实包漂移，
而 SideStore 对 `size` / `version` 不一致的容忍度是"直接装不上"。

### 5.2 实现：`scripts/gen_altsource.py`

纯标准库（`zipfile` / `plistlib` / `hashlib`），流程：

1. 打开 IPA，定位 `Payload/*.app`（**排除** `PlugIns/*.appex` 里的 Info.plist——那里也有
   一个 `CFBundleIdentifier`，取错就变成 `...topshelf`）；
2. 读 `CFBundleIdentifier` / `CFBundleShortVersionString` / `CFBundleVersion` /
   `MinimumOSVersion` / 所有 `NS*UsageDescription`；
3. 从 IPA 里挑体积最大的 `AppIcon*.png` 当源图标（`Assets.car` 里那张 1024 取不出来，
   但 iOS IPA 通常会额外落一份 `AppIcon60x60@3x.png`）；
4. **校验**：命令行传的期望版本号 ≠ IPA 里的 → 直接 exit 2，除非显式 `--allow-version-mismatch`；
5. 读上一次的 `apps.json`，按 `(version, buildVersion)` 去重后把新版本插到最前，
   保留历史版本（`--max-versions 20`）——这样 SideStore 的"版本历史"能看到旧包；
6. 输出 `apps.json` + `icon.png`。

**幂等性已实测**：同一次构建重复跑，`versions` 不会重复追加。

### 5.3 发布方式：独立 `altstore` 分支，不需要 GitHub Pages

推送 `apps.json` + `icon.png` 到 `altstore` 分支，订阅地址直接用 raw：

```
https://raw.githubusercontent.com/YimingZhanshen/VoidLink_YMZS_Auto_Build/altstore/apps.json
```

好处：
- 不用开 Pages、不用配 CNAME、不占 artifact 配额；
- raw.githubusercontent.com 对 SideStore 是稳定的（Erosion-CN 就是这么发的）；
- `Integration` 分支保持纯净（只做上游镜像），生成的产物不会污染 sync 的 diff。

代价：`raw.githubusercontent.com` 在中国大陆经常被墙，SideStore 里可能拉不动。
如果你的设备走代理就没问题；否则备选是把 `apps.json` 也 attach 到 release，
用 `https://github.com/.../releases/latest/download/apps.json`（走 github.com，同样有墙问题），
再或者放你自己的服务器（你有宝塔，`ymzs.qzz.io` 那条线）。

### 5.4 上线后的日常

| 场景 | 行为 |
|---|---|
| 上游有新提交 | sync → build → release → 更新 `altstore` 分支 |
| 上游无提交、上次已发布 | 三个 job 全跳过，只有一个 ubuntu 任务空跑约 30 秒 |
| 上次构建/发布失败 | 自动重试（因为没有 tag），连续失败会开 issue |
| 想强制重发 | Actions → Run workflow → `force_build=true` |
| 只想验证编译不想改源 | `skip_altsource=true` |

---

## 6. 可选：60 天 cron 保活

公开仓库连续 60 天无提交，GitHub 会自动停掉 `schedule`。
你的 sync 在上游有提交时会产生 merge push，所以只要上游活跃就不会触发；
但 `The-Fried-Fish` 一旦停更，你的自动构建会在 60 天后静默死亡。

保守做法（该文件我没有放进交付目录，想加再加）：

```yaml
name: Keepalive
on:
  schedule:
    - cron: '0 3 1 * *'          # 每月 1 号
  workflow_dispatch:
permissions:
  contents: write
jobs:
  touch:
    if: github.event_name == 'schedule'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { ref: Integration }
      - run: |
          git config user.name  github-actions[bot]
          git config user.email github-actions[bot]@users.noreply.github.com
          date -u +%FT%TZ > .keepalive
          git add .keepalive
          git commit -m "chore: keepalive $(date -u +%F)" || exit 0
          git push
```

代价是每月一条噪音提交；如果你嫌脏，就把上面那段注释掉，改用"上游停更时手动点一次"。

---

## 7. 交付物与落地状态

```
voidlink-ci/
├── .github/workflows/build.yml     # 改好的工作流（评审结论已落到代码里）
├── scripts/gen_altsource.py        # IPA → apps.json 生成器（含版本一致性护栏）
├── scripts/make_test_ipa.py        # 本地造测试 IPA（验证生成器用）
├── scripts/Info.plist              # 测试用 Info.plist（从仓库取的原文）
└── altstore/source-config.json     # 源外观 / 文案配置
```

### 已落地（线上可验证）

| 项 | 状态 |
|---|---|
| `.github/workflows/build.yml` | ✅ 已推到 `Integration`（提交 `43625686`，后经 action 升级为 `a6de7b3c`） |
| `scripts/gen_altsource.py` | ✅ 已推送 |
| `altstore/source-config.json` | ✅ 已推送 |
| `altstore/icon.png` | ✅ 已推送（取自工程 `1024x icon.png`，1024×1024） |
| `docs/CI-REVIEW.md` / `docs/VoidLink-CI.md` | ✅ 已推送 |
| 首次构建验证 | ✅ run [48756669701](https://github.com/YimingZhanshen/VoidLink_YMZS_Auto_Build/actions/runs/48756669701)：sync 12s → build 7m20s → release 26s → altsource 15s，全绿 |
| 产物版本号 | ✅ `2026.12.11` / build `104`（归档后断言通过，不再是 `0.0.1`/`x`） |
| `altstore` 分支 | ✅ 已自动创建，含 `apps.json` + `icon.png` |

实测构建环境：Xcode 26.6 / iPhoneOS SDK 26.5（SDK≥26 检查生效）。

### 订阅地址（现在就能用）

```
https://raw.githubusercontent.com/YimingZhanshen/VoidLink_YMZS_Auto_Build/altstore/apps.json
```

SideStore：`Sources` → 右上角 `+` → 粘贴。

### 日常操作

| 场景 | 做法 |
|---|---|
| 上游更新 | 自动，无需干预（每天 UTC 18:00 检查） |
| 强制重发一次 | Actions → Run workflow → `force_build=true` |
| 只想验证编译不改源 | `skip_altsource=true` |
| 锁死 runner | Settings → Variables 加 `MACOS_RUNNER=macos-26` |

### 本地自测生成器（不需要 macOS）

```bash
python3 scripts/make_test_ipa.py            # 造一个假 IPA
python3 scripts/gen_altsource.py \
  --ipa scripts/fixture/VoidLink-2026.12.10-abcdef1.ipa \
  --out-dir out --download-url https://example.com/x.ipa \
  --config altstore/source-config.json \
  --version 2026.12.10.412 --build-version 412
```

已实测：正常生成 ✓ / 增量合并保留历史 ✓ / 重复跑幂等 ✓ / 版本不一致拦截 ✓。

---

## 8. 遗留与下一步

| 项 | 说明 |
|---|---|
| `scripts/make_test_ipa.py`、`scripts/Info.plist` | 只是本地自测夹具，没有推仓库（不需要进 CI 环境）。要一起管起来再提交。 |
| 60 天 cron 保活 | 未启用，见 §6。要不要加看你对噪音提交的容忍度。 |
| `raw.githubusercontent.com` 可达性 | 大陆网络常拉不动。若你设备不走代理，可改为把 `apps.json` 也挂到 release 或放自己服务器。 |
| 构建缓存 | DerivedData 缓存已保留；若哪天出现陈旧索引导致编译怪错，用 `clean_cache=true` 绕过。 |
