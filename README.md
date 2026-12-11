<img src="https://raw.githubusercontent.com/YimingZhanshen/VoidLink_YMZS_Auto_Build/Integration/altstore/icon.png" width="112" align="right" alt="VoidLink" />

# VoidLink · 自动构建版

把上游每一次 `Integration` 提交，变成你侧载器里能点的「更新」。

[![build](https://img.shields.io/github/actions/workflow/status/YimingZhanshen/VoidLink_YMZS_Auto_Build/build.yml?branch=Integration&label=build)](https://github.com/YimingZhanshen/VoidLink_YMZS_Auto_Build/actions/workflows/build.yml)
[![latest](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2FYimingZhanshen%2FVoidLink_YMZS_Auto_Build%2Faltstore%2Fapps.json&query=%24.apps%5B0%5D.version&label=latest&color=243ddc)](https://github.com/YimingZhanshen/VoidLink_YMZS_Auto_Build/releases/latest)
[![release](https://img.shields.io/github/v/release/YimingZhanshen/VoidLink_YMZS_Auto_Build?label=release&color=243ddc)](https://github.com/YimingZhanshen/VoidLink_YMZS_Auto_Build/releases)
[![downloads](https://img.shields.io/github/downloads/YimingZhanshen/VoidLink_YMZS_Auto_Build/total?color=243ddc)](https://github.com/YimingZhanshen/VoidLink_YMZS_Auto_Build/releases)
[![license](https://img.shields.io/github/license/YimingZhanshen/VoidLink_YMZS_Auto_Build)](https://github.com/YimingZhanshen/VoidLink_YMZS_Auto_Build/blob/Integration/LICENSE.txt)
[![platform](https://img.shields.io/badge/iOS%20%7C%20iPadOS-14.0%2B-243ddc)](#)

<h3 align="center">📲 一键添加软件源</h3>

```text
https://raw.githubusercontent.com/YimingZhanshen/VoidLink_YMZS_Auto_Build/altstore/apps.json
```

<p align="center">
<code>SideStore</code> → Sources → <code>+</code> → 粘贴地址 &nbsp;·&nbsp;
<code>AltStore</code> → Browse → Sources → <code>+</code> → 粘贴地址
</p>

> **这不是 VoidLink 官方仓库。** 本仓库是 [`The-Fried-Fish/VoidLink`](https://github.com/The-Fried-Fish/VoidLink-previously-moonlight-zwm) 的下游自动构建仓库，不含任何修改后的源码，只做一件事：
> **拉上游 → 编译 → 打包 → 发 IPA → 更新软件源**，全流程无人值守。

---

## 这是什么

| | |
|---|---|
| **上游源码** | [`The-Fried-Fish/VoidLink-previously-moonlight-zwm`](https://github.com/The-Fried-Fish/VoidLink-previously-moonlight-zwm) `Integration` 分支 |
| **本仓库** | 只做自动构建与分发，不改一行上游代码 |
| **产物** | 未签名 IPA · 约 19 MB · 最低 iOS / iPadOS 14.0 |
| **构建时机** | 每天 UTC 18:00（北京时间 02:00）检查上游，有新提交就构建 |
| **签名** | **不提供签名**。侧载工具会用你自己的证书重签后安装 |

VoidLink 是一款 iOS / iPadOS 上的**游戏串流客户端**，基于 [moonlight-iOS](https://github.com/moonlight-stream/moonlight-ios) 深度重构，由 True砖家 @ Bilibili 及社区开发者维护。配合 PC 端的 [Sunshine](https://github.com/LizardByte/Sunshine) 类主机程序，可以在 iPhone / iPad 上以低延迟串流你的 PC 游戏。

相比传统 Moonlight 客户端，VoidLink 主打**触屏操作**与**手柄适配**：自定义屏幕按键布局、体感瞄准、麦克风重定向、以及大量针对手游场景的打磨。

本自动构建版与 App Store 版**功能一致**，都是同一份源码编译出来的，区别只在分发方式和更新节奏。

---

## 为什么要用这个源

| | App Store 版 | 本自动构建版 |
|---|---|---|
| 获取方式 | 一次性付费 | 免费，但占一个侧载名额 |
| 更新速度 | 随商店审核 | 上游每次提交**当天** |
| App 体积 | 商店优化后 | 未签名原始包，约 19 MB |
| 稳定性 | 官方签名，不会掉签 | 取决于你自己的证书（通常 7 天 / 1 年） |
| 版本回退 | 做不到 | 源里保留最近 20 个历史版本 |
| 使用门槛 | 无 | 需要 SideStore / AltStore / TrollStore |

**如果 App Store 版能满足你，请直接买** —— [App Store 链接](https://apps.apple.com/cn/app/voidlink/id6747717070)。
那是支持上游开发者最直接的方式。

这个源存在的意义是另外三件事 👇

1. **抢先体验** —— 上游 `Integration` 分支一有提交就能装，不用等商店审核；
2. **跟不上商店区** —— 部分账号 / 地区买不到，或不想为一个串流客户端付费；
3. **可回退** —— 新版本在你的设备上有问题，源里能直接装回上一个 build。

---

## 每日构建做什么

```
┌─────────────┐   ┌──────────────┐   ┌───────────┐   ┌────────────┐
│ 检查上游提交 │ → │ Xcode 归档编译 │ → │ 打 tag 发版 │ → │ 更新软件源  │
└─────────────┘   └──────────────┘   └───────────┘   └────────────┘
```

几个刻意做对的细节：

- **版本号真注入**：编译时写入 `MARKETING_VERSION=YYYY.MM.DD` 与 `CURRENT_PROJECT_VERSION=构建号`，归档后再回读 `Info.plist` 断言。版本号没注入成功会直接失败，而不是发一个用户永远收不到更新的包。
- **对上游变更零假设**：上游新增隐私权限、换 SDK、改最低系统版本，全部从 IPA 里**自动读取**写进软件源，不靠手写维护。
- **发布成功才打 tag**：构建或发布失败的轮次会自动在下一轮重试，连续失败会开 issue，不会静默挂掉。
- **软件源增量更新**：`apps.json` 自动保留历史版本，重复构建幂等，不会出现重复条目。

详细的技术说明见 [docs/CI-REVIEW.md](docs/CI-REVIEW.md)。

---

## 常见问题

<details>
<summary><b>装的时候提示「未签名」或直接失败？</b></summary>

本仓库只产出**未签名** IPA。你需要用 SideStore / AltStore / Sideloadly / TrollStore 等工具，配自己的 Apple ID 或证书重签后安装。仓库不提供、也不能提供证书。
</details>

<details>
<summary><b>为什么版本号长这样：<code>2026.12.11</code> / build <code>105</code>？</b></summary>

日期代表构建日，build 号是 CI 的运行序号，单调递增。这样侧载器能正确判断「有新版本」。

上游工程里没有规范的版本号（长期是 `0.0.1`），所以这里用日期串，而不是伪造一个语义化版本。
</details>

<details>
<summary><b>能和 App Store 版共存吗？</b></summary>

不能。两者是同一个 Bundle ID（`com.voidlink.tf.iOS`），会被视为同一个 App 互相覆盖。

想共存可以自己用 Sideloadly 之类工具改 Bundle ID 重签（会失去 iCloud / 手柄配件等系统集成）。
</details>

<details>
<summary><b>掉签了怎么办？</b></summary>

免费 Apple ID 签的包 7 天到期，付费开发者账号 1 年。到期后重新在侧载器里点一次安装即可，**存档不会丢**（除非你卸载了 App）。

用 SideStore 的话建议装配套的无线刷新，可以自动续签。
</details>

<details>
<summary><b>想装回上一个版本？</b></summary>

点击上表里的 `downloads` 徽章进 release 列表，找到你要的版本手动下载 IPA 安装。软件源的 `apps.json` 里也保留了最近 20 个版本的直链。
</details>

<details>
<summary><b>国内加不进去源？</b></summary>

`raw.githubusercontent.com` 在大陆经常不可达。设备走代理一般没问题；不走代理的话，可以从 [Releases](https://github.com/YimingZhanshen/VoidLink_YMZS_Auto_Build/releases) 手动下载 IPA 安装，只是没有一键更新。
</details>

<details>
<summary><b>这个源会不会哪天停了？</b></summary>

仓库是公开的，任何人都能 fork 自己跑一套（CI 配置全在 `.github/workflows/build.yml`）。上游 `The-Fried-Fish/VoidLink` 一旦停更，这里自然也就没有新构建。
</details>

---

## 自己构建

不需要 macOS 也能验证软件源生成逻辑（Windows / Linux 均可）：

```bash
python3 scripts/gen_altsource.py \
  --ipa VoidLink.app.ipa \
  --out-dir out \
  --download-url https://example.com/VoidLink.ipa \
  --config altstore/source-config.json
```

在 macOS 上直接编译上游：

```bash
git clone -b Integration https://github.com/The-Fried-Fish/VoidLink-previously-moonlight-zwm.git
cd VoidLink-previously-moonlight-zwm
xcodebuild -project VoidLink.xcodeproj -scheme VoidLink \
  -configuration Release -destination 'generic/platform=iOS' \
  archive -archivePath build/VoidLink.xcarchive \
  CODE_SIGN_IDENTITY="" CODE_SIGNING_REQUIRED=NO CODE_SIGNING_ALLOWED=NO
```

需要 **Xcode 26+ / iOS 26 SDK**（上游用到了 `VTFrameProcessor` 等新 API）。

---

## 关于上游与致谢

- **VoidLink** — [True砖家 (True Zhuangjia) @ Bilibili](https://b23.tv/A0F9v7n) 与 [The-Fried-Fish](https://github.com/The-Fried-Fish) 及社区开发者维护。App Store 版是支持原作者的最佳方式。
- **moonlight-iOS** — [moonlight-stream](https://github.com/moonlight-stream/moonlight-ios) 团队的开创性工作，VoidLink 由此 fork 而来。
- **Sunshine** — PC 端串流主机，VoidLink 的服务端搭档。
- **本仓库** — 构建流水线与软件源由 [ymzs](https://github.com/YimingZhanshen) 维护，纯粹为了自己更新方便而顺手开源。

---

## 许可证与免责

- 上游与本仓库均遵循 **GPL-3.0**，完整许可证见 [LICENSE.txt](https://github.com/YimingZhanshen/VoidLink_YMZS_Auto_Build/blob/Integration/LICENSE.txt)。
- 本仓库分发的 IPA 由**公开源码编译**而来，构建过程完全可复现，不含任何私有修改。
- 与 Apple、Moonlight、Sunshine、VoidLink 官方均无隶属关系。
- 侧载涉及你自己的 Apple ID 与设备保修政策，风险自负。

---

<sub>如果这个源帮你省了点折腾，给个 ⭐ 就是最大的支持 —— 也是让它更容易被下一个需要的人搜到的唯一办法。</sub>
