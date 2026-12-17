#!/usr/bin/env python3
"""Raspberry Pi camera -> Waveshare 1.3inch LCD HAT viewfinder.

Usage:
    python3 viewfinder.py            # camera live view
    python3 viewfinder.py --test     # display test pattern (no camera needed)

Requires the system packages: python3-picamera2 python3-libcamera
python3-spidev python3-pil python3-numpy python3-gpiozero python3-rpi.gpio
"""

import argparse
import sys
import time

from PIL import Image, ImageDraw, ImageFont

from lcd import LCD, WIDTH, HEIGHT

# --- Super 8 viewfinder emulation -----------------------------------------
# Pinhole FOV: crop_fraction = tan(fov_target/2) / tan(fov_cam/2)
#            = (frame_dim / target_focal) / (sensor_dim / cam_focal)
# IMX477 sensor ~6.30 x 4.71 mm (1/2.3"), stock lens 6 mm.
# Super 8 gate 5.79 x 4.01 mm, emulated lens 7 mm.
CAM_SENSOR_MM = (6.30, 4.71)
CAM_FOCAL_MM = 6.0
S8_FRAME_MM = (5.79, 4.01)
S8_FOCAL_MM = 7.0


def s8_crop_fraction():
    """Horizontal FOV match: 7mm on S8 gate width vs 6mm on IMX477 width."""
    sw, _ = CAM_SENSOR_MM
    fw, _ = S8_FRAME_MM
    return (fw / S8_FOCAL_MM) / (sw / CAM_FOCAL_MM)


def center_crop(img, fraction, axis="x"):
    w, h = img.size
    if axis == "x":
        cw = int(w * fraction)
        x = (w - cw) // 2
        return img.crop((x, 0, x + cw, h))
    ch = int(h * fraction)
    y = (h - ch) // 2
    return img.crop((0, y, w, y + ch))


def square_crop(img):
    """Center-crop to a square so aspect is preserved on the 240x240 panel."""
    w, h = img.size
    s = min(w, h)
    x, y = (w - s) // 2, (h - s) // 2
    return img.crop((x, y, x + s, y + s)).resize(
        (WIDTH, HEIGHT), Image.Resampling.BILINEAR)


def make_test_frame(t):
    """Color bars + moving box + FPS-ish counter for display testing."""
    img = Image.new("RGB", (WIDTH, HEIGHT))
    d = ImageDraw.Draw(img)
    colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255),
              (255, 255, 0), (0, 255, 255), (255, 0, 255), (255, 255, 255)]
    w = WIDTH // len(colors)
    for i, c in enumerate(colors):
        d.rectangle([i * w, 0, (i + 1) * w, HEIGHT - 60], fill=c)
    x = int((t * 60) % (WIDTH - 40))
    d.rectangle([x, HEIGHT - 50, x + 40, HEIGHT - 10], fill=(255, 128, 0))
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 20)
    except OSError:
        font = ImageFont.load_default()
    d.text((10, 10), f"test {int(t)}s", fill=(255, 255, 0), font=font)
    return img


def run_camera(lcd: LCD, args):
    from picamera2 import Picamera2

    picam = Picamera2()
    config = picam.create_video_configuration(
        main={"size": (args.cam_width, args.cam_height), "format": "RGB888"},
        controls={"FrameRate": args.fps},
    )
    picam.configure(config)
    picam.start()

    fraction = s8_crop_fraction()
    print(f"S8 viewfinder: {fraction:.3f} of width "
          f"({1 / fraction:.2f}x horizontal zoom, 7mm on Super 8)")

    try:
        frame_count = 0
        t0 = time.monotonic()
        while True:
            frame = picam.capture_array()
            img = Image.fromarray(frame)
            if fraction < 1.0:
                img = center_crop(img, fraction)
            if args.rotation:
                img = img.rotate(args.rotation, expand=True)
            if args.flip:
                img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            img = square_crop(img)
            lcd.show(img)
            frame_count += 1
            if frame_count % 30 == 0:
                dt = time.monotonic() - t0
                print(f"{frame_count / dt:.1f} fps", flush=True)
                t0 = time.monotonic()
                frame_count = 0
    except KeyboardInterrupt:
        pass
    finally:
        picam.stop()
        picam.close()


def run_test(lcd: LCD):
    try:
        t0 = time.monotonic()
        while True:
            lcd.show(make_test_frame(time.monotonic() - t0))
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--test", action="store_true", help="show test pattern instead of camera")
    # Panel MADCTL (0x70) rotates the framebuffer 90 deg, so 90 is the
    # "no visible rotation" default. Use 0/180/270 to change orientation.
    p.add_argument("--rotation", type=int, default=90,
                   choices=(0, 90, 180, 270),
                   help="rotate camera image counter-clockwise")
    p.add_argument("--flip", action="store_true", help="mirror camera image horizontally")
    p.add_argument("--fps", type=float, default=30.0)
    p.add_argument("--cam-width", type=int, default=640)
    p.add_argument("--cam-height", type=int, default=480)
    p.add_argument("--spi-speed", type=int, default=40_000_000,
                   help="SPI clock in Hz")
    args = p.parse_args()

    lcd = LCD(spi_speed_hz=args.spi_speed)
    try:
        if args.test:
            run_test(lcd)
        else:
            run_camera(lcd, args)
    finally:
        lcd.backlight(False)
        lcd.close()


if __name__ == "__main__":
    sys.exit(main())
