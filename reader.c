/*
 * 在 SRAM 里运行的 SPI Flash 读取程序 (只读, 不会擦写任何东西)
 *
 * SPI2:  CS = PA8    SCK = PB13   MISO = PB14   MOSI = PB15
 *
 * 电脑端通过 J-Link 访问 g_box:
 *   写 addr、len, 再把 req 加 1  ->  数据读进 g_buf 后 done 等于 req
 */
#include <stdint.h>

#define REG(a)          (*(volatile uint32_t *)(a))

#define CRM_APB2EN      REG(0x40021018)
#define CRM_APB1EN      REG(0x4002101C)
#define GPIOA_CFGHR     REG(0x40010804)
#define GPIOA_SCR       REG(0x40010810)
#define GPIOA_CLR       REG(0x40010814)
#define GPIOB_CFGHR     REG(0x40010C04)
#define SPI2_CTRL1      REG(0x40003800)
#define SPI2_STS        REG(0x40003808)
#define SPI2_DT         REG(0x4000380C)
#define IWDG_KEY        REG(0x40003000)

#define PIN_CS          (1u << 8)       /* PA8 */
#define BUF_SIZE        0x4000

volatile struct {
    uint32_t magic;     /* 0x53504952 = 已就绪 */
    uint32_t jedec;     /* 9Fh 读到的 ID */
    uint32_t addr;
    uint32_t len;
    uint32_t addr4;     /* 1 = 用 4 字节地址读 (容量超过 16MB) */
    uint32_t req;
    uint32_t done;
} g_box;

uint8_t g_buf[BUF_SIZE];

static uint8_t spi_xfer(uint8_t v)
{
    while (!(SPI2_STS & 2)) { }         /* TDBE */
    SPI2_DT = v;
    while (!(SPI2_STS & 1)) { }         /* RDBF */
    return (uint8_t)SPI2_DT;
}

static void cs_low(void)  { GPIOA_CLR = PIN_CS; }

static void cs_high(void)
{
    while (SPI2_STS & 0x80) { }         /* BF */
    GPIOA_SCR = PIN_CS;
}

static void spi_init(void)
{
    CRM_APB2EN |= (1u << 0) | (1u << 2) | (1u << 3);    /* IOMUX, GPIOA, GPIOB */
    CRM_APB1EN |= (1u << 14);                   /* SPI2 */

    GPIOA_SCR = PIN_CS;
    GPIOA_CFGHR = (GPIOA_CFGHR & ~0x0000000Fu) | 0x00000003u;   /* PA8 推挽输出 */
    /* PB13/PB15 复用推挽, PB14 浮空输入 */
    GPIOB_CFGHR = (GPIOB_CFGHR & 0x000FFFFFu) | 0xB4B00000u;

    /* 主机, 模式0, 8位, 高位先发, 软件片选, PCLK/2 (8MHz 时钟下为 4MHz) */
    SPI2_CTRL1 = (1u << 9) | (1u << 8) | (1u << 2);
    SPI2_CTRL1 |= (1u << 6);
}

static void flash_read(uint32_t addr, uint8_t *p, uint32_t len)
{
    cs_low();
    if (g_box.addr4) {
        spi_xfer(0x13);
        spi_xfer(addr >> 24);
    } else {
        spi_xfer(0x03);
    }
    spi_xfer(addr >> 16);
    spi_xfer(addr >> 8);
    spi_xfer(addr);
    while (len--)
        *p++ = spi_xfer(0xFF);
    cs_high();
}

int main(void)
{
    volatile uint32_t n;
    uint32_t id;

    spi_init();

    cs_low();                           /* 退出掉电模式 */
    spi_xfer(0xAB);
    cs_high();
    for (n = 0; n < 1000; n++) { }

    cs_low();
    spi_xfer(0x9F);
    id  = (uint32_t)spi_xfer(0xFF) << 16;
    id |= (uint32_t)spi_xfer(0xFF) << 8;
    id |= spi_xfer(0xFF);
    cs_high();

    g_box.jedec = id;
    g_box.magic = 0x53504952;

    for (;;) {
        uint32_t req = g_box.req;

        IWDG_KEY = 0xAAAA;
        if (req != g_box.done) {
            uint32_t len = g_box.len;
            if (len > BUF_SIZE)
                len = BUF_SIZE;
            flash_read(g_box.addr, g_buf, len);
            g_box.done = req;
        }
    }
}
