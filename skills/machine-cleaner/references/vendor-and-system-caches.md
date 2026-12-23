# 厂商与系统级缓存（扫描器覆盖不到的大户）

`analyze.ps1` 报的「Safe to clean」只覆盖签名库里的缓存项。本机 2026-12-08 实测它报 **0.69 GB**，而实际可回收 **18.6 GB**——差在下面这几处。**给用户出清单前必须补查这三类。**

## 一、NVIDIA App OTA 下载缓存（最大单块，本机 7.84 GB）

**路径**：`C:\ProgramData\NVIDIA Corporation\NVIDIA app\UpdateFramework\ota-artifacts\`

**子目录**：
- `grd` — Game Ready Driver 的 OTA 下载包与解压缓存
- `crd` — Creator/Studio Ready Driver（NVIDIA App 内部仍用老缩写）
- `post-processing` — 解压后的中间文件

**性质**：**NVIDIA 官方已确认的程序 bug** —— 通过 NVIDIA App 做 OTA 驱动升级后，旧版安装包不会被自动清理，部分用户系统盘被吃掉 20 GB 以上。这些是纯下载缓存，**不是正在运行的驱动本体，也不是 DriverStore 的回滚备份**。

来源：快科技 2026-10-15（新浪科技转载）、HKEPC 独立报道同一问题、NVIDIA 官方论坛用户反馈。三个独立来源一致 —— 按「重要结论两次以上一致」标准采信。

**能删**：删 `grd`、`crd`、`post-processing` 下的**旧版本子文件夹**。

**不能删**：
- `ota-artifacts` 父文件夹本身（NVIDIA App 正在更新时会报错）
- 正在进行的驱动更新任务进行中时不要动，等它结束

**代价**：下次更新驱动重新下载（几百 MB 起）。

**操作**：资源管理器需先开「显示隐藏的项目」，`ProgramData` 默认隐藏。

## 二、SleepStudy 睡眠诊断日志（本机 1.09 GB / 4559 个 .etl）

**路径**：`C:\Windows\System32\SleepStudy`

**性质**：Modern Standby 与屏幕唤醒的 ETW 诊断数据，2024-10 起持续累积。典型占用 0.2–2 GB。

**能删**：`ScreenOnPowerStudyTraceSession-*.etl` 与 `UserNotPresentSession*.etl` 中**日期较早**的文件。

**不能删**：
- `SleepStudy` 文件夹本身（结构要保留）
- 当天日期和正在写入的会话文件（会报占用，跳过即可）

**代价**：几乎没有——Windows 会自动重建新会话。删之前如果要做电源问题排查，先跑 `powercfg /sleepstudy` 生成一份报告留档。

微软 Answers 与 TenForums 均有实践记录支持此做法。

## 三、其他容易被漏掉的系统级占用

| 路径 | 本机体积 | 性质 | 处理 |
|---|---:|---|---|
| `C:\Windows\Installer` | 1.41 GB | MSI 安装缓存，卸载/修复要用 | **不动** |
| `C:\Windows\SystemApps` | 1.37 GB | 系统应用 | **不动** |
| `C:\Windows\WinSxS` | 17.56 GB | 组件存储 | 只能 DISM，本机实测 0 收益 |
| `C:\Windows\System32\config` | 2.40 GB | 注册表 | **不动** |
| `C:\Windows\SoftwareDistribution` | 0.03 GB | 更新下载缓存 | 空了就不用管 |
| `C:\Windows.old` | 本机不存在 | 旧系统备份 | 存在时可用「磁盘清理」清 |

## 四、为什么扫描器报得这么少

签名库 `app-signatures.json` 是白名单式的：只有被显式声明为 cache 的路径才进「可回收」。DriverStore、NVIDIA OTA、SleepStudy 都不在签名库里，所以：

- `AD` 类会把 DriverStore 列成 **inventory only**，不进可回收额度
- `MS` 类覆盖了 WPS、ESP-IDF，但**没有 NVIDIA App**
- SleepStudy 完全没有对应类别

**结论：`analyze.ps1` 的输出是下限不是上限。** 要给用户一份诚实的清单，必须另跑：

1. `pnputil /enum-drivers` → 见 `driverstore-cleanup.md`
2. `C:\ProgramData` 一级目录逐个核算（本机 NVIDIA Corporation 7.94 GB 就是这样发现的）
3. `C:\Windows` 一级目录逐个核算（System32 27.36 GB → DriverStore 18.79 GB 就是这样发现的）
4. `C:\Windows\System32\SleepStudy` 体积

## 五、注意硬链接重复计算

`C:\Windows\System32` 报 27.36 GB，但其中大量文件是 WinSxS 的硬链接（DISM 报 WinSxS 实际 12.05 GB，其中 8.14 GB 与系统共享）。**普通递归统计会把同一份数据算两遍**，`C:\Windows` 一级目录相加会超过整盘已用量。

要看真实占用用 `measure-space.ps1`（NTFS 分配字节 + 硬链接去重）。给用户报数时说明这一点，别让「System32 27 GB」这种数字吓到人。
