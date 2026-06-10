# tinyscreen-usb-stream

Stream video or display a slideshow on a [TinyScreen+](https://tinycircuits.com/products/tinyscreenplus) over USB serial from your computer.

![TinyScreen+ playing video](placeholder.jpg)

---

## What's in this repo

| File | Description |
|---|---|
| `TinyScreenReceiver.ino` | Arduino sketch — upload this to your TinyScreen+ |
| `stream_to_tinyscreen.py` | Streams a video file to the TinyScreen+ in real time |
| `slideshow_to_tinyscreen.py` | Sends a folder of images as a slideshow with custom durations |

---

## Requirements

### Hardware
- [TinyScreen+](https://tinycircuits.com/products/tinyscreenplus)
- USB cable

### Software
- Python 3
- Arduino IDE with the TinyScreen library installed

Install Python dependencies:
```bash
pip install pyserial opencv-python numpy
```

---

## Setup

1. Open `TinyScreenReceiver.ino` in the Arduino IDE
2. Select **Tools → Board → TinyScreen+**
3. Upload the sketch to your TinyScreen+

---

## Usage

### Stream a video

```bash
python3 stream_to_tinyscreen.py your_video.mp4
```

- The video will be scaled and cropped to fit the 96×64 screen automatically
- If your video is already 96×64 it will be sent as-is with no processing overhead
- Streams at up to ~8fps over USB at 1Mbps baud

**Controls:** top-left button on the TinyScreen+ = Pause / Play

---

### Slideshow from a folder of images

```bash
python3 slideshow_to_tinyscreen.py /path/to/images/
```

Supports `.png`, `.jpg`, `.jpeg`. Images are displayed in alphabetical order — prefix filenames with `01_`, `02_` etc. to control the order.

**Controls:** top-left button = skip to next image

#### Setting display duration per image

Create a `durations.txt` file inside your images folder:

```
# filename        seconds
slide1.png        5
slide2.png        2.5
intro.png         10
```

Any image not listed will show for 3 seconds by default. Decimals are supported.

#### Extracting frames from a video for use as a slideshow

```bash
python3 extract_frames.py your_video.mp4 /path/to/images/
```

This extracts one frame per second by default and writes a matching `durations.txt` automatically. You can control the extraction rate:

```bash
python3 extract_frames.py your_video.mp4 images 0.5   # one frame every 2 seconds
python3 extract_frames.py your_video.mp4 images 2     # two frames per second
```

---

## How it works

The Python script encodes each frame as **BGR565 big-endian** (the TinyScreen+'s native pixel format) and sends it over USB serial using a simple protocol:

```
[0xDE 0xAD 0xBE 0xEF] [12288 bytes of pixel data] [1 byte XOR checksum]
```

The Arduino sketch verifies the magic header and checksum before drawing each frame. Corrupt or incomplete frames are rejected and the script retries automatically.

Key detail: the Arduino sketch calls `setBitDepth(1)` to enable 16-bit color mode. Without this the display silently drops every second byte, causing black vertical lines across the entire image.

---

## Troubleshooting

**Black vertical lines across the image**
Make sure `setBitDepth(1)` is present in `setup()` in the Arduino sketch.

**Wrong colors (blue shows as orange etc.)**
The pixel format must be BGR565 big-endian. Do not swap to RGB565.

**Video plays slower than expected**
At 1Mbps baud each frame is ~98,304 bits, giving a theoretical max of ~10fps. Real throughput with ACK overhead is around 7–8fps. This is a hardware limitation of USB serial on the TinyScreen+.

**No port found**
Check the USB cable is connected and the sketch is uploaded. On Linux the port may be `/dev/ttyACM0` instead of `/dev/cu.usbmodem*`.

**`No READY received`**
The sketch may not be uploaded yet, or the baud rate in the sketch doesn't match the Python script (both must be `1000000`).

---

## License

MIT
