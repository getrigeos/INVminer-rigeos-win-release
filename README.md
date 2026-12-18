# INVminer-rigeos-win-release

RigeOS Windows miner package wrapping the official [INVminer](https://github.com/getrigeos/INVminer-Release) Windows x64 release with RigeOS R-scripts (`adapter: "r-scripts"`, protocol v1). Requires **RigeOS Win Client 0.1.39+** and **rigeos-win-miner-sdk 1.1.0+**.

- Supports all six public INVminer coins: **Z0** (`z0`), **MCA** (`mercahash-v2`), **NEB** (`nebhash`), **Proxima** (`PROX` / `PROXIMA`), **QUAN**, and **NOID**.
- Built byte-for-byte from the official `invminer-vX.Y.Z.W-windows-x86_64.zip` (single unified `invminer.exe`, `neb-datasets.bin`, licenses and notices unmodified; launcher BAT/PS1 scripts excluded).
- `R-config.wsf`, `R-run.wsf`, `R-stats.wsf`, and generated `rigeos-miner.json` sit at the ZIP root:
  - **Proxima / QUAN / NOID / MCA / Z0**: launches `invminer.exe` with the client-assigned local HTTP `--api-port` / `--api-token`; `R-stats.wsf` reads `http://127.0.0.1:<port>/stats`.
  - **NEB**: launches unified `invminer.exe --coin neb` directly in-process with `--dataset`, `--plain`, and `--stats <data_dir>\neb-stats.json`; `R-stats.wsf` reads `neb-stats.json` after validating file freshness and PID match.
- Contains no wallet, pool account, password, or launcher scripts. Overclocking, fans, and temperature protection are managed by RigeOS Win Client.
- Business parameters stay visible in the flight sheet: `--coin` is the flight sheet's algorithm as-is, the worker goes into `-u wallet.worker` for every coin (no separate `-w`), and if the extra arguments already contain a parameter R-config would generate (`--coin`/`-a`, `-o`/`--pool`, `-u`/`--user`, `-w`/`--worker`, `-p`/`--pass`, `-d`/`--devices`/`--device`, `--pool-failover-mode`, `--cpu`/`--cpu-only`), R-config does not generate that group again; `runtime.json` lists these groups in `business_args`. `reserved_args` only blocks client wiring, overclocking and info-only parameters. CPU-only mining works for NEB and NOID only (`cpu_only_coins`). `--pool-failover-mode` works for NEB, PROX and NOID only; MCA and QUAN do not accept it (invminer 2.3.0.10 exits with UM-CFG-0004 on MCA).

## Build and verify

```sh
python3 pack.py --sdk ../rigeos-win-miner-sdk --output dist
python3 pack.py --verify dist/INVminer-rigeos-win-2.3.0.10.zip \
  --sdk ../rigeos-win-miner-sdk \
  --upstream dist/invminer-v2.3.0.10-windows-x86_64.zip \
  --public-url https://github.com/getrigeos/INVminer-rigeos-win-release/releases/download/v2.3.0.10/INVminer-rigeos-win-2.3.0.10.zip
```

Example Windows flight sheets (wallet-free) are under `examples/`.

---

## 中文说明

将 [INVminer 官方 Windows 发行版](https://github.com/getrigeos/INVminer-Release) 封装为 RigeOS Win Client 标准 R-scripts 矿工包（`adapter: "r-scripts"`，协议 v1）。需配合 **RigeOS Win Client 0.1.39+** 与 **rigeos-win-miner-sdk 1.1.0+** 使用。

- 支持官方 Windows 统一包的全部 6 个公开币种：**Z0**（`z0`）、**MCA**（`mercahash-v2`）、**NEB**（`nebhash`）、**Proxima**（`PROX` / `PROXIMA`）、**QUAN**、**NOID**。
- 逐字节原样复用官方 `invminer-vX.Y.Z.W-windows-x86_64.zip` 中的单一可执行文件 `invminer.exe`、`neb-datasets.bin` 及许可证/声明文件，不含官方启动 BAT/PS1 脚本。
- 包根目录包含 `R-config.wsf`、`R-run.wsf`、`R-stats.wsf` 及工具生成的 `rigeos-miner.json`：
  - **Proxima / QUAN / NOID / MCA / Z0**：启动 `invminer.exe` 并绑定客户端分配的本地 `--api-port` / `--api-token`，由 `R-stats.wsf` 请求 `GET /stats` 读取实时算力与份额。
  - **NEB**：直接以单进程方式启动 `invminer.exe --coin neb`，写入 `<data_dir>\neb-stats.json`，由 `R-stats.wsf` 校验文件新鲜度与 PID 一致后上报（优先采用 60s 滚动均速）。
- 不含任何钱包地址、矿池账户、密码或测试机状态；超频、风扇与温控统一交由 RigeOS Win Client 管理。
- 业务参数一律在飞行表里体现：`--coin` 直接用飞行表的算法值，所有币种的 worker 都写进 `-u 钱包.worker`（不再另发 `-w`）；额外参数里已经写了 R-config 会生成的参数（`--coin`/`-a`、`-o`/`--pool`、`-u`/`--user`、`-w`/`--worker`、`-p`/`--pass`、`-d`/`--devices`/`--device`、`--pool-failover-mode`、`--cpu`/`--cpu-only`），R-config 就不再生成该组；这些分组列在 `runtime.json` 的 `business_args`。`reserved_args` 只拦客户端技术接线、超频和只打印信息的参数。纯 CPU 只支持 NEB 和 NOID（`cpu_only_coins`）。`--pool-failover-mode` 只支持 NEB、PROX、NOID；MCA 和 QUAN 不接受这个参数（invminer 2.3.0.10 遇到 MCA 带它会报 UM-CFG-0004 退出）。
- 示例 Windows 飞行表位于 `examples/` 目录（不含钱包，导入时填写）。
