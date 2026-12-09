# 驱动存储（DriverStore）清理

`C:\Windows\System32\DriverStore\FileRepository` 是 C 盘最容易被忽视的大户。本机 2026-12-08 实测 **18.79 GB / 908 个目录 / 184 个已发布驱动包**，其中 26 组设备存在多版本，可回收 **9.69 GB**。

`analyze.ps1` 的 `AD` 类只做只读核算、不报可回收量，所以**这个数字必须自己算**。

## 一、先摸清家底

```cmd
pnputil /enum-drivers
```

每个包 8 行，关键三行：

```
Published Name:     oem183.inf        ← 删除时用这个
Original Name:      nvltsi.inf        ← 分组用这个
Driver Version:     11/28/2026 32.0.15.7283
```

统计口径：`FileRepository` 下的目录名形如 `nvltsi.inf_amd64_e4dbb90a7474cba3`，按 **`.inf_` 前缀**分组才能对上设备；直接按 `_` 切分会把 `.inf` 切掉，导致永远匹配不上（曾经踩过，白算一遍得到 0.00 GB）。

## 二、【坑】日期排序必须解析，不能按字符串

`Driver Version` 的日期是 **`MM/DD/YYYY`**。直接按字符串降序排会得到荒谬结果：

```
'11/06/2024' > '09/20/2026'     ← 字符串比较，11 比 09 大
```

本机实测：`nvpcf.inf` 的最新版是 `oem170.inf`（2026-09-20），但字符串排序会把 `oem53.inf`（2024-11-06）排在第一位。**照着删就会把最新驱动删掉、留着两年前的**。

正确做法：正则取出 `(\d{2})/(\d{2})/(\d{4})`，按 `年-月-日` 转成日期对象再排序。

```powershell
$dt = [datetime]::ParseExact($m.Groups[1].Value + '/' + $m.Groups[2].Value + '/' + $m.Groups[3].Value, 'MM/dd/yyyy', $null)
```

## 三、删除策略

**同一 `Original Name` 有多版本时，只保留日期最新的一个，其余可删。**

```cmd
:: 先建还原点，再导出清单备份
pnputil /enum-drivers > C:\DriverInventory.txt

:: 逐个删（一次一个，看返回值）
pnputil /delete-driver oem180.inf
```

### 为什么一律不加 /force

微软文档明确：`pnputil /delete-driver` **不带 `/force` 时，Windows 会拒绝删除正在被设备使用的驱动包**并返回错误。这就是内置保护——**删不掉就说明还在用，放弃即可，不要强行**。

`/force` 只适用于「确认与任何活动硬件无关、且正常删除失败」的孤立包。显卡、存储控制器、网卡、主板芯片组的驱动一旦误删，设备直接不工作。

### 保留哪些、删哪些（本机 2026-12-08 实测）

| 设备 | 保留 | 可删 | 可回收 |
|---|---|---|---:|
| `nvltsi.inf`（NVIDIA） | `oem183.inf` 2026-11-28 | `oem180.inf`、`oem157.inf` | 5.81 GB |
| `iigd_dch.inf`（Intel 核显） | `oem155.inf` 2026-06-17 | `oem12.inf`、`oem15.inf` | 3.60 GB |
| `nvpcf.inf`（NVIDIA） | `oem170.inf` 2026-09-20 | 其余 8 个 | 约 0.1 GB |
| 其余 23 组 | 日期最新者 | 其余 | 约 0.18 GB |

`nvltsi.inf` 那 3 个包各约 2.9 GB，是单组最大的；`iigd_dch.inf` 3 个包合计 5.78 GB。

## 四、可回收量怎么估

按设备分组：`可回收 = 该设备所有版本目录体积之和 − 最大那份`

只能当估算——`oemXX.inf` 和 `FileRepository` 目录名里的 hash 无法直接映射，所以「最大那份」不一定就是「最新那份」。真实回收量以删除后复测为准。

## 五、替代方案

**Windows 自带「磁盘清理」里的「设备驱动程序包」**（`cleanmgr` → 清理系统文件）也能清一部分，但：
- 不是所有 Windows 版本都显示这一项
- 清不掉旧驱动回退文件时会静默跳过
- **没有「设备驱动程序包」选项不代表系统异常，更不要因此去 FileRepository 手动删目录**

直接删 `FileRepository` 里的文件夹是**错的**：驱动存储内部有数据库索引，手删目录会和索引不一致，导致后续驱动安装失败。

## 六、执行顺序

1. 建系统还原点
2. `pnputil /enum-drivers > C:\DriverInventory.txt` 备份
3. 重启一次（有待重启更新时，先让更新落盘）
4. 逐个 `pnputil /delete-driver oemXX.inf`，不加 `/force`
5. 删完复测 `DISM /Online /Cleanup-Image /AnalyzeComponentStore` 与 C 盘可用空间
