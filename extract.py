"""从 SPI Flash 镜像 (MBR + FAT) 里导出所有文件。

用法:  python extract.py [镜像文件] [输出目录]
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
u16 = lambda b, o: struct.unpack_from("<H", b, o)[0]
u32 = lambda b, o: struct.unpack_from("<I", b, o)[0]


class Fat:
    def __init__(self, img):
        base = 0
        if img[0x36:0x39] != b"FAT" and img[510:512] == b"\x55\xaa":
            base = u32(img, 446 + 8) * 512          # MBR 第一个分区
        b = img[base:base + 512]
        self.img = img
        self.bps = u16(b, 11)
        self.spc = b[13]
        rsv, nfat, nroot = u16(b, 14), b[16], u16(b, 17)
        total = u16(b, 19) or u32(b, 32)
        spf = u16(b, 22) or u32(b, 36)
        assert self.bps in (512, 1024, 2048, 4096) and self.spc, "不是 FAT 文件系统"
        self.fat_off = base + rsv * self.bps
        self.root_off = self.fat_off + nfat * spf * self.bps
        root_secs = (nroot * 32 + self.bps - 1) // self.bps
        self.data_off = self.root_off + root_secs * self.bps
        clusters = (total - (self.data_off - base) // self.bps) // self.spc
        self.bits = 12 if clusters < 4085 else 16 if clusters < 65525 else 32
        self.root = (img[self.root_off:self.data_off] if self.bits != 32
                     else self.chain(u32(b, 44)))
        self.info = "分区偏移 0x%X, FAT%d, 扇区 %d 字节, 簇 %d 字节, 容量 %.1f MB" % (
            base, self.bits, self.bps, self.bps * self.spc, total * self.bps / 1048576)

    def next(self, c):
        if self.bits == 12:
            v = u16(self.img, self.fat_off + c * 3 // 2)
            return v >> 4 if c & 1 else v & 0xFFF
        if self.bits == 16:
            return u16(self.img, self.fat_off + c * 2)
        return u32(self.img, self.fat_off + c * 4) & 0x0FFFFFFF

    def chain(self, c):
        end = {12: 0xFF8, 16: 0xFFF8, 32: 0x0FFFFFF8}[self.bits]
        size, out, seen = self.bps * self.spc, bytearray(), set()
        while 2 <= c < end and c not in seen:
            seen.add(c)
            off = self.data_off + (c - 2) * size
            out += self.img[off:off + size]
            c = self.next(c)
        return bytes(out)

    def walk(self, data, path=""):
        lfn = ""
        for i in range(0, len(data), 32):
            e = data[i:i + 32]
            if len(e) < 32 or e[0] == 0:
                break
            if e[0] == 0xE5:
                lfn = ""
                continue
            if e[11] == 0x0F:                       # 长文件名项
                part = (e[1:11] + e[14:26] + e[28:32]).decode("utf-16le", "replace")
                lfn = part.split("\0")[0] + lfn
                continue
            name = e[:8].decode("gbk", "replace").rstrip()
            ext = e[8:11].decode("gbk", "replace").rstrip()
            name = lfn or (name + "." + ext if ext else name)
            lfn = ""
            if e[11] & 0x08 or name in (".", ".."):
                continue
            cluster = u16(e, 26) | (u16(e, 20) << 16 if self.bits == 32 else 0)
            full = path + name
            if e[11] & 0x10:
                yield from self.walk(self.chain(cluster), full + "/")
            else:
                size = u32(e, 28)
                yield full, self.chain(cluster)[:size], size


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "spiflash.bin")
    dst = os.path.abspath(sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "files"))
    fs = Fat(open(src, "rb").read())
    print(fs.info)
    count = total = bad = 0
    for name, data, size in fs.walk(fs.root):
        path = os.path.abspath(os.path.join(dst, name))
        if not path.startswith(dst + os.sep):       # 防止异常文件名写到目录外
            print("跳过可疑文件名:", repr(name))
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        if len(data) != size:
            bad += 1
            print("不完整:", name, len(data), "/", size)
        count += 1
        total += size
    print("导出 %d 个文件, 共 %.2f MB, 不完整 %d 个 -> %s" % (count, total / 1048576, bad, dst))


if __name__ == "__main__":
    main()
