#!/bin/bash
set -eu
g++ -std=c++20 -O3 -march=native -fopenmp -ffast-math movie.cpp -o "$1"/movie -lpng
