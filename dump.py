"""把板子上的 SPI Flash 整片读到电脑 (只读)。

用法:  python dump.py [输出文件]
读取程序下载到 SRAM 运行, 读完复位, 芯片内部 Flash 里的程序不受影响。
"""
import hashlib
import os
import re
import struct
import sys
import time

import pylink

HERE = os.path.dirname(os.path.abspath(__file__))
JLINK_DLL = r"C:\Program Files\SEGGER\JLink_V794h\JLink_x64.dll"
JLINK_SN = 69403959
DEVICE = "Cortex-M4"        # 只读写 SRAM, 用通用内核即可 (pylink 查不到支持包里的器件名)
CHUNK = 0x4000
RAM = 0x20000000
VTOR = 0xE000ED08


def symbol(name):
    text = open(os.path.join(HERE, "out", "reader.map"), encoding="latin-1").read()
    return int(re.search(r"^\s+%s\s+(0x[0-9a-f]+)\s+Data" % name, text, re.M).group(1), 16)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "spiflash.bin")
    box, buf = symbol("g_box"), symbol("g_buf")
    code = open(os.path.join(HERE, "out", "reader.bin"), "rb").read()

    j = pylink.JLink(lib=pylink.library.Library(JLINK_DLL))
    j.open(serial_no=JLINK_SN)
    try:
        j.set_tif(pylink.enums.JLinkInterfaces.SWD)
        j.connect(DEVICE, speed=4000)

        def rd(off):
            return j.memory_read32(box + off, 1)[0]

        # 复位停住 -> 程序写进 SRAM -> 从它的向量表启动
        j.reset(halt=True)
        j.memory_write8(RAM, list(code))
        sp, pc = struct.unpack_from("<II", code)
        j.memory_write32(box, [0] * 7)
        j.memory_write32(VTOR, [RAM])
        j.register_write("R13 (SP)", sp)
        j.register_write("R15 (PC)", pc & ~1)
        j.restart()

        deadline = time.time() + 3
        while rd(0) != 0x53504952:
            if time.time() > deadline:
                raise RuntimeError("读取程序没有启动")
            time.sleep(0.01)

        jedec = rd(4)
        cap_code = jedec & 0xFF
        print("JEDEC ID: %06X" % jedec)
        if jedec in (0, 0xFFFFFF) or not 0x10 <= cap_code <= 0x19:
            raise RuntimeError("没有读到有效的 Flash ID, 检查硬件")
        size = 1 << cap_code
        print("容量: %d MB" % (size >> 20))
        j.memory_write32(box + 16, [1 if size > 0x1000000 else 0])

        seq = 0

        def read_chunk(addr):
            nonlocal seq
            seq += 1
            j.memory_write32(box + 8, [addr, CHUNK])
            j.memory_write32(box + 20, [seq])
            end = time.time() + 3
            while rd(24) != seq:
                if time.time() > end:
                    raise RuntimeError("读取超时, 地址 0x%X" % addr)
            return bytes(j.memory_read8(buf, CHUNK))

        data = bytearray()
        start = time.time()
        for addr in range(0, size, CHUNK):
            data += read_chunk(addr)
            if (addr + CHUNK) % 0x100000 == 0:
                print("  %2d / %d MB  (%.0f s)" % ((addr + CHUNK) >> 20, size >> 20,
                                                    time.time() - start), flush=True)

        # 抽查: 均匀挑 16 块重读一遍
        for i in range(16):
            addr = (size // 16 * i) // CHUNK * CHUNK
            if read_chunk(addr) != data[addr:addr + CHUNK]:
                raise RuntimeError("两次读取不一致, 地址 0x%X" % addr)

        with open(out, "wb") as f:
            f.write(data)
        print("抽查一致, 已保存: %s" % out)
        print("SHA256: %s" % hashlib.sha256(data).hexdigest())
    finally:
        try:
            if j.target_connected():
                j.reset(halt=False)     # 回到内部 Flash 里的程序
        finally:
            j.close()


if __name__ == "__main__":
    main()
