# htp-device-simflow

[English](#english) | [中文](#chinese)

---

## English

A zero-dependency, production-ready Python framework for high-throughput first-principles (VASP) workflow orchestration, Slurm HPC queue management, automated convergence recovery, and headless status visualization.

### Key Features

- **Dynamic Slurm Concurrency Control**: Monitors live Slurm queue status (`squeue`) to throttle job submissions and enforce cluster resource quotas automatically.
- **Streaming Log State Machine**: Parses `OUTCAR` and `OSZICAR` files in a memory-safe streaming pass to detect electronic SCF oscillations, truncation errors, and ionic convergence.
- **Automated Error Recovery**: Diagnoses failed or unconverged runs and automatically adjusts `INCAR` mixing/algorithm tags for seamless job resubmission.
- **Headless Dual-Backend Reporting**: Exports structured `CSV`/`JSON` summaries alongside standalone `HTML`/`SVG` monitoring dashboards without external plotting dependencies.

### Quick Start

bash
# Run full inspection, reporting, and dashboard generation on demo dataset
python3 simflow.py all -d examples

---

<a id="chinese"></a>

## 中文

零第三方依赖的工业级 Python 高通量第一性原理（VASP）计算调度框架，集成了 Slurm 超算队列并发控制、日志流式状态诊断、异常参数自愈重算及无头（Headless）可视化监控看板。

### 核心特性

- **Slurm 队列动态并发控制**：实时轮询 `squeue` 队列负载，自动控制批量作业提交节奏，避免超占节点配额或引发调度器拥塞。
- **日志流式状态机解析**：针对超算大文件 I/O 优化，流式解析 `OUTCAR` 与 `OSZICAR`，精准识别电子步（SCF）震荡、截断报错与离子步收敛状态。
- **异常自愈与断点重算**：自动诊断未收敛算例病因，动态调整 `INCAR` 电子步混合参数或求解算法并触发断点重交。
- **无头双后端可视化看板**：不依赖 `matplotlib` 等重型库，直接导出结构化 `CSV`/`JSON` 统计报表与原生 `SVG`/`HTML` 交互式监控看板。

### 快速上手

bash
# 基于内置公开测试样例运行状态扫描、报表导出与看板生成全流程
python3 simflow.py all -d examples

```
