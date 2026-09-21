#!/usr/bin/env bash
# Jetson board survey for the inventory project (Phase 0).
# Run ON THE JETSON:  bash 00_survey.sh
# Degrades gracefully on non-Jetson Linux (prints "not found" instead of erroring).
# Paste the entire output block back into the planning session.

set -u

section() { printf '\n== %s ==\n' "$1"; }
have()    { command -v "$1" >/dev/null 2>&1; }

echo "===== INVENTORY PHASE-0 SURVEY ====="
echo "date:     $(date -Is)"
echo "hostname: $(hostname)"
echo "arch:     $(uname -m)   kernel: $(uname -r)"

section "Jetson identity"
if [ -f /proc/device-tree/model ]; then
  tr -d '\0' < /proc/device-tree/model; echo
else
  echo "not a Jetson (/proc/device-tree/model missing)"
fi
[ -f /etc/nv_tegra_release ] && cat /etc/nv_tegra_release || echo "L4T release file not found"
dpkg -l 2>/dev/null | grep -i nvidia-jetpack || echo "nvidia-jetpack package not found"

section "Power mode (benchmarks are meaningless unless MAXN + jetson_clocks)"
have nvpmodel && sudo -n nvpmodel -q 2>/dev/null || echo "nvpmodel not found or needs sudo (run: sudo nvpmodel -q)"
have jetson_clocks && sudo -n jetson_clocks --show 2>/dev/null | head -5 || echo "jetson_clocks not found or needs sudo"

section "Memory"
free -h
swapon --show 2>/dev/null || echo "no swap"

section "Disk"
df -h / /home 2>/dev/null | sort -u
lsblk -d -o NAME,SIZE,MODEL 2>/dev/null | grep -iv loop || true

section "CUDA"
have nvcc && nvcc --version | tail -2 || echo "nvcc not on PATH"
ls -d /usr/local/cuda* 2>/dev/null || echo "no /usr/local/cuda*"

section "tegrastats snapshot (3s)"
if have tegrastats; then timeout 3 tegrastats 2>/dev/null | head -2; else echo "tegrastats not found"; fi

section "Docker"
have docker && docker --version || echo "docker not found"
have docker && docker info 2>/dev/null | grep -iE 'runtime|storage driver' || true
have nvidia-ctk && nvidia-ctk --version || echo "nvidia-ctk (container toolkit) not found"

section "Tailscale"
if have tailscale; then
  tailscale version | head -1
  tailscale status --self 2>/dev/null | head -3 || tailscale status 2>/dev/null | head -3
  echo "-- HTTPS cert readiness (needs MagicDNS + HTTPS certs enabled in admin console):"
  tailscale cert 2>&1 | head -2
else
  echo "tailscale not found"
fi

section "Boot target (headless frees ~1GB RAM)"
systemctl get-default 2>/dev/null || echo "systemctl not available"

section "Python"
python3 --version 2>/dev/null || echo "python3 not found"
python3 -c 'import torch; print("torch", torch.__version__, "cuda:", torch.cuda.is_available())' 2>/dev/null || echo "torch not installed"
python3 -c 'import onnxruntime as o; print("onnxruntime", o.__version__, o.get_available_providers())' 2>/dev/null || echo "onnxruntime not installed"

section "Listening ports"
if have ss; then ss -tln 2>/dev/null | head -15
elif have netstat; then netstat -tln 2>/dev/null | head -15
else echo "ss/netstat not available"; fi

echo
echo "===== END SURVEY ====="
