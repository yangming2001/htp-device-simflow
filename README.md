# HTP-Device-SimFlow

面向 Linux / Slurm HPC 集群的高通量第一性原理与器件多步仿真自动化工作流（零重型依赖，兼容 Python 3.6+）。

## 快速体验
python3 simflow.py all -d examples

## 核心模块
- parser.py: 逐行流式解析 OUTCAR（RELAX / SCF / NSCF），导出结构化 CSV/JSON
- scheduler.py: Slurm 队列并发流控与 SCF 震荡不收敛异常自愈重算
- pipeline.py: RELAX -> SCF -> BAND/WF 多步依赖链自动推进
- visualizer.py: Matplotlib 无头渲染 / 纯标准库 SVG/HTML 双后端监控看板
