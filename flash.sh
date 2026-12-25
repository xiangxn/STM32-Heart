#!/usr/bin/env bash
# 检查 ST-LINK -> 清理缓存并编译 -> 询问是否烧录到 STM32 -> 烧录后回读校验
set -euo pipefail

decode_chip_name() {
    case "$1" in
        412) echo "STM32F10x 小容量 (Low-density)" ;;
        410) echo "STM32F10x 中容量 (Medium-density, 如 F103C8)" ;;
        414) echo "STM32F10x 大容量 (High-density)" ;;
        418) echo "STM32F10x 互联型 (Connectivity line)" ;;
        *)   echo "未知型号" ;;
    esac
}

cd "$(dirname "$0")"

# ---------- 查找工具 ----------
if command -v pio >/dev/null 2>&1; then
    PIO="$(command -v pio)"
elif [ -x "$HOME/.local/bin/pio" ]; then
    PIO="$HOME/.local/bin/pio"
else
    echo "未找到 pio 命令，请先安装 PlatformIO。"
    exit 1
fi

OPENOCD="${OPENOCD:-}"
if [ -z "$OPENOCD" ]; then
    if [ -x "$HOME/.platformio/packages/tool-openocd/bin/openocd" ]; then
        OPENOCD="$HOME/.platformio/packages/tool-openocd/bin/openocd"
    elif command -v openocd >/dev/null 2>&1; then
        OPENOCD="$(command -v openocd)"
    fi
fi

# ---------- 1. 检查 ST-LINK ----------
echo "== [1/4] 检查 ST-LINK"

USB_INFO="$(system_profiler SPUSBDataType 2>/dev/null || true)"

if ! printf '%s\n' "$USB_INFO" | grep -q "Vendor ID: 0x0483"; then
    echo "未发现设备"
    exit 1
fi

# 提取 ST-LINK 的 USB 信息块
USB_BLOCK="$(printf '%s\n' "$USB_INFO" | awk '
    function flush() {
        if (blk ~ /Vendor ID: 0x0483/) {
            print "  USB 名称: " name
            n = split(blk, a, "\n")
            for (i = 1; i <= n; i++) {
                if (a[i] ~ /Product ID|Vendor ID/) {
                    gsub(/^[[:space:]]+/, "", a[i])
                    print "  " a[i]
                }
            }
        }
    }
    /^[[:space:]]+[^[:space:]].*:$/ {
        if (name != "") flush()
        name = $0
        gsub(/^[[:space:]]+|[[:space:]]+$/, "", name)
        sub(/:$/, "", name)
        blk = ""
        next
    }
    { blk = blk $0 "\n" }
    END { if (name != "") flush() }
')"

echo "发现 ST-LINK:"
printf '%s\n' "$USB_BLOCK"

if [ -z "$OPENOCD" ]; then
    echo "  未找到 openocd，无法读取目标芯片信息（可运行: pio pkg install -g --tool platformio/tool-openocd）"
    exit 1
fi

OC_OUT="$("$OPENOCD" -f interface/stlink.cfg -c "transport select swd" -f target/stm32f1x.cfg \
    -c "init" -c "reset halt" -c "mdw 0xE0042000 1" -c "mdh 0x1FFFF7E0 1" -c "resume" -c "shutdown" 2>&1 || true)"

if ! printf '%s\n' "$OC_OUT" | grep -q "Examination succeed"; then
    echo "  已发现 ST-LINK USB 设备，但无法连接目标芯片（请检查 SWD 接线和供电）"
    printf '%s\n' "$OC_OUT" | grep -iE "error|voltage|unable" | sed 's/^/  /' || true
    exit 1
fi

oc_line() { printf '%s\n' "$OC_OUT" | grep -m1 -E "$1" || true; }

FW_LINE="$(oc_line 'STLINK')"
VOLT_LINE="$(oc_line 'Target voltage')"
DPIDR_LINE="$(oc_line 'DPIDR')"
CPU_LINE="$(oc_line 'processor detected')"
DEV_HEX="$(printf '%s\n' "$OC_OUT" | awk '/^0xe0042000:/ {print $2; exit}')"
FLASH_HEX="$(printf '%s\n' "$OC_OUT" | awk '/^0x1ffff7e0:/ {print $2; exit}')"

echo "  固件: ${FW_LINE#*: }"
echo "  目标电压: $(printf '%s\n' "$VOLT_LINE" | sed -E 's/.*Target voltage: *//') V"
echo "  SWD: DPIDR $(printf '%s\n' "$DPIDR_LINE" | sed -E 's/.*DPIDR *//')"
echo "  CPU: $(printf '%s\n' "$CPU_LINE" | sed -E 's/.*\] *//')"

if [ -n "$DEV_HEX" ]; then
    DEV=$((16#$DEV_HEX))
    DEV_ID_HEX="$(printf '%03x' $((DEV & 0xFFF)))"
    REV_ID_HEX="$(printf '%04x' $((DEV >> 16)))"
    echo "  芯片: $(decode_chip_name "$DEV_ID_HEX") (DEV_ID 0x${DEV_ID_HEX}, REV_ID 0x${REV_ID_HEX})"
fi

if [ -n "$FLASH_HEX" ]; then
    echo "  Flash: $((16#$FLASH_HEX)) KB"
fi

# ---------- 2. 清理缓存并编译 ----------
echo ""
echo "== [2/4] 清理缓存并编译"
"$PIO" run -t clean
"$PIO" run
echo "编译完成"

# ---------- 3. 询问是否烧录 ----------
echo ""
echo "== [3/4] 是否烧录到 STM32"
printf "输入 y 回车烧录，直接回车不烧录: "
read -r answer || answer=""
if [ "$answer" != "y" ] && [ "$answer" != "Y" ]; then
    echo "已跳过烧录"
    exit 0
fi

echo "开始烧录..."
"$PIO" run -t upload
echo "烧录完成"

# ---------- 4. 烧录后连接设备并输出关键信息 ----------
echo ""
echo "== [4/4] 烧录后连接设备并校验"

FW_BIN="$(ls .pio/build/*/firmware.bin 2>/dev/null | head -1 || true)"
if [ -z "$FW_BIN" ]; then
    echo "  未找到 firmware.bin，无法校验"
    exit 1
fi

POST_OUT="$("$OPENOCD" -f interface/stlink.cfg -c "transport select swd" -f target/stm32f1x.cfg \
    -c "init" -c "reset halt" \
    -c "mdw 0xE0042000 1" -c "mdh 0x1FFFF7E0 1" \
    -c "verify_image $FW_BIN 0x08000000 bin" \
    -c "mdw 0x08000000 2" \
    -c "resume" -c "shutdown" 2>&1 || true)"

if ! printf '%s\n' "$POST_OUT" | grep -q "Examination succeed"; then
    echo "  烧录后无法连接目标芯片"
    exit 1
fi

POST_DEV_HEX="$(printf '%s\n' "$POST_OUT" | awk '/^0xe0042000:/ {print $2; exit}')"
POST_FLASH_HEX="$(printf '%s\n' "$POST_OUT" | awk '/^0x1ffff7e0:/ {print $2; exit}')"
FW_SIZE="$(wc -c < "$FW_BIN" | tr -d ' ')"

if [ -n "$POST_DEV_HEX" ]; then
    POST_DEV=$((16#$POST_DEV_HEX))
    POST_DEV_ID_HEX="$(printf '%03x' $((POST_DEV & 0xFFF)))"
    echo "  芯片: $(decode_chip_name "$POST_DEV_ID_HEX") (DEV_ID 0x${POST_DEV_ID_HEX})"
fi

if [ -n "$POST_FLASH_HEX" ]; then
    FLASH_KB=$((16#$POST_FLASH_HEX))
    PERCENT="$(awk -v s="$FW_SIZE" -v t="$((FLASH_KB * 1024))" 'BEGIN { printf "%.1f", s * 100 / t }')"
    echo "  Flash: ${FLASH_KB} KB"
    echo "  固件: ${FW_BIN} (${FW_SIZE} 字节, 占 Flash ${PERCENT}%)"
else
    echo "  固件: ${FW_BIN} (${FW_SIZE} 字节)"
fi

VERIFY_LINE="$(printf '%s\n' "$POST_OUT" | grep -m1 '^verified ' || true)"
if [ -n "$VERIFY_LINE" ]; then
    echo "  回读校验: 通过 (${VERIFY_LINE})"
else
    echo "  回读校验: 失败 — Flash 内容与 firmware.bin 不一致"
    printf '%s\n' "$POST_OUT" | grep -E 'mismatch|^diff |Error' | head -5 | sed 's/^/    /' || true
    exit 1
fi

VECTOR_LINE="$(printf '%s\n' "$POST_OUT" | awk '/^0x08000000:/ {print $2 " " $3; exit}')"
if [ -n "$VECTOR_LINE" ]; then
    set -- $VECTOR_LINE
    echo "  向量表: 初始 MSP=0x$1, 复位入口=0x$2"
fi
echo "烧录并校验完成"
