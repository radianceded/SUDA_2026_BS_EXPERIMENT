# 奶蛙桌宠

一个通过 Swift 和 AppKit 实现的 macOS 悬浮桌宠。在当前屏幕的右下方出现，可以拖动，轻点会挥手，约 1.6 秒后回到待机。按住拖动超过约 4 个屏幕逻辑点就算拖动，松手不会触发挥手。右键或双指点按奶蛙，选择「退出奶蛙」。

## 运行与构建

已有应用包时，双击「奶蛙桌宠.app」即可，无需安装第三方库。此版本完全在本地运行。重新构建需要 macOS 和 Xcode Command Line Tools，在本目录运行下列命令。

```sh
./build.command
open "build/奶蛙桌宠.app"
```

脚本为当前 Mac 的处理器架构编译，并对生成的应用做本地临时签名。主窗口采用非激活面板，以浮动层级显示在普通窗口之上，不会因切换其他应用而隐藏。

## 验证交互

在已登录的 macOS 图形桌面运行 `./test.command`。它创建临时面板，向面板投递鼠标事件，检查移动距离、拖放和点击的区分、动画播放和复位，然后关闭测试面板。它不会接管系统指针。

## 素材

作者为 Ti，来自 [TarelX/Milk-Frog 的固定版本](https://github.com/TarelX/Milk-Frog/tree/8aee23b074ca1ab203dc60b0ab1146f53289cf03/assets/generated/young/animations/frames)。使用 idle 与 wave 各八帧，原图未经修改。素材许可及作者说明随附于 Assets/LICENSE 和 Assets/NOTICE.md。窗口、交互逻辑和构建脚本均为本实验实现。

此版本仅提供桌面客户端，没有服务端或数据库。
