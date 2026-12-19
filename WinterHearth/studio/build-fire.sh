#!/bin/bash
set -eu
g++ -std=c++20 -O3 -ffast-math -fopenmp -march=native cache.cpp -lpng -o "$1"/cache
OMP_NUM_THREADS=10 "$1"/cache "$1"/fire
