#!/bin/bash
#SBATCH -J Si_relax
#SBATCH -N 1
#SBATCH -n 32
mpirun vasp_std
