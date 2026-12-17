"""ST7789 driver for the Waveshare Zero LCD HAT A / 1.3inch (240x240, SPI1).

Pinout per Zero_LCD_HAT_A_Demo (1inch3_spi1ce0.py):
    SPI1 bus 1, device 0 (CE0)
    RST = GPIO27
    DC  = GPIO22
    BL  = GPIO19
"""

import os
import time

# GPIO19 (backlight) can't be claimed through lgpio on this board;
# use the RPi.GPIO pin factory like the Waveshare demo does.
os.environ.setdefault("GPIOZERO_PIN_FACTORY", "rpigpio")

import numpy as np
import spidev
from gpiozero import DigitalOutputDevice
from PIL import Image

SPI_BUS = 1
SPI_DEV = 0
PIN_DC = 22
PIN_RST = 27
PIN_BL = 19

WIDTH = 240
HEIGHT = 240


class LCD:
    def __init__(self, spi_speed_hz=40_000_000):
        self.dc = DigitalOutputDevice(PIN_DC)
        self.rst = DigitalOutputDevice(PIN_RST)
        self.bl = DigitalOutputDevice(PIN_BL, initial_value=True)

        self.spi = spidev.SpiDev(SPI_BUS, SPI_DEV)
        self.spi.max_speed_hz = spi_speed_hz
        self.spi.mode = 0

        self.init_display()

    # ---- low-level -----------------------------------------------------

    def _cmd(self, cmd, *data):
        self.dc.off()
        self.spi.writebytes([cmd])
        if data:
            self.dc.on()
            self.spi.writebytes(bytes(data))
        self.dc.on()

    def _data(self, data):
        self.dc.on()
        if isinstance(data, (bytes, bytearray)):
            self.spi.writebytes(bytes(data))
        else:
            self.spi.writebytes([data])

    # ---- init ----------------------------------------------------------

    def reset(self):
        self.rst.on()
        time.sleep(0.01)
        self.rst.off()
        time.sleep(0.01)
        self.rst.on()
        time.sleep(0.01)

    def init_display(self):
        self.reset()

        self._cmd(0x36)
        self._data(0x70)  # MADCTL: orientation used by Waveshare demo

        self._cmd(0x3A)
        self._data(0x05)  # 16-bit color

        self._cmd(0xB2)
        for v in (0x0C, 0x0C, 0x00, 0x33, 0x33):
            self._data(v)

        self._cmd(0xB7)
        self._data(0x35)

        self._cmd(0xBB)
        self._data(0x19)

        self._cmd(0xC0)
        self._data(0x2C)

        self._cmd(0xC2)
        self._data(0x01)

        self._cmd(0xC3)
        self._data(0x12)

        self._cmd(0xC4)
        self._data(0x20)

        self._cmd(0xC6)
        self._data(0x0F)

        self._cmd(0xD0)
        self._data(0xA4)
        self._data(0xA1)

        self._cmd(0xE0)
        for v in (0xD0, 0x04, 0x0D, 0x11, 0x13, 0x2B, 0x3F, 0x54,
                  0x4C, 0x18, 0x0D, 0x0B, 0x1F, 0x23):
            self._data(v)

        self._cmd(0xE1)
        for v in (0xD0, 0x04, 0x0C, 0x11, 0x13, 0x2C, 0x3F, 0x44,
                  0x51, 0x2F, 0x1F, 0x1F, 0x20, 0x23):
            self._data(v)

        self._cmd(0x21)  # inversion on
        self._cmd(0x11)  # sleep out
        time.sleep(0.12)
        self._cmd(0x29)  # display on
        time.sleep(0.05)

    # ---- drawing --------------------------------------------------------

    def set_window(self, x0, y0, x1, y1):
        self._cmd(0x2A)
        self._data(bytes((0x00, x0 & 0xFF, 0x00, (x1 - 1) & 0xFF)))
        self._cmd(0x2B)
        self._data(bytes((0x00, y0 & 0xFF, 0x00, (y1 - 1) & 0xFF)))
        self._cmd(0x2C)

    def _to_rgb565(self, img: Image.Image) -> bytes:
        """PIL RGB image -> big-endian RGB565 bytes."""
        arr = np.asarray(img.convert("RGB"), dtype=np.uint16)
        r = (arr[..., 0] >> 3) << 11
        g = (arr[..., 1] >> 2) << 5
        b = arr[..., 2] >> 3
        v = (r | g | b).astype(">u2")
        return v.tobytes()

    def show(self, img: Image.Image):
        """Push a PIL image to the display. Scales to 240x240 if needed."""
        if img.size != (WIDTH, HEIGHT):
            img = img.resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)
        data = self._to_rgb565(img)
        self.set_window(0, 0, WIDTH, HEIGHT)
        self.dc.on()
        # chunk to keep write buffers small
        for i in range(0, len(data), 4096):
            self.spi.writebytes(data[i:i + 4096])

    def backlight(self, on: bool):
        self.bl.value = bool(on)

    def close(self):
        self.spi.close()
        self.dc.close()
        self.rst.close()
        self.bl.close()
