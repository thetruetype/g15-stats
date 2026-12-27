# g15-stats

Turns the LCD of a Logitech G15 keyboard into a small panel for Linux, with
system stats, music controls, and a clock with weather and a timer. It is a
single Python program with no dependencies outside the standard library.

| | |
|---|---|
| ![CPU, RAM and GPU usage](docs/usage.png) | ![Music](docs/music.png) |
| ![Temperatures](docs/temperatures.png) | ![Network](docs/network.png) |
| ![Disks](docs/disks.png) | ![Clock and weather](docs/clock.png) |

## Buttons

The round button switches page. The four oblong buttons depend on the page:

| Page | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| System | CPU, RAM and GPU | Temperatures | Network | Free disk space |
| Music | Previous | Play or pause | Next | Mute |
| Clock | Start a pomodoro | Add a minute (hold for more) | Pause or resume | Stop |

When a timer ends the display switches to the clock and flashes. Any button
silences it. A pomodoro is followed by a break.

## Requirements

- Logitech G15 v1 (USB `046d:c222`) or v2 (`046d:c227`). Only v1 has been
  tried on real hardware.
- Linux with systemd and Python 3.9 or later.
- GPU usage: an AMD card with `amdgpu`, or an NVIDIA card with NVIDIA's driver.
- Music: a player that supports MPRIS, such as Spotify, Firefox or Chromium.
- Mute and the timer's sound: PipeWire with WirePlumber (`wpctl`, `pw-play`) and
  `sound-theme-freedesktop`.

## Install

```
git clone https://github.com/thetruetype/g15-stats.git
cd g15-stats
sudo ./install.sh
```

Run it from your own account, since the service runs as the user who called
`sudo`. It starts at boot. System stats and the clock work before you log in,
music and sound after. Run the script again to update.

To remove everything but the settings file:

```
sudo ./install.sh --remove
```

## Settings

Edit `~/.config/g15-stats.conf`. Changes take effect within a few seconds, with
no need to reinstall. The installer creates the file from `g15-stats.conf.example`
the first time and never overwrites it.

| Setting | Default | |
|---|---|---|
| `pages` | `system, music, clock` | Pages and their order. The first is the start page. |
| `language` | `auto` | `en`, `sv` or `auto` |
| `location` | empty | Place for the weather, such as `Stockholm` or `Paris, France`. Empty means no weather. |
| `pomodoro`, `break` | `25`, `5` | Minutes |
| `sound` | `yes` | Sound when the timer ends |
| `sound_volume` | `50` | Volume of that sound, 0-100. Try it with `g15-stats --test-sound`. |
| `network_unit` | `Mbit/s` | `Mbit/s` or `MB/s` |
| `disks` | empty | Up to three folders, such as `/, /home`. Empty finds them automatically. |

The weather comes from [Open-Meteo](https://open-meteo.com/). The place is sent
there when `location` is set. Nothing else is sent anywhere.

## Troubleshooting

```
journalctl -u g15-stats -n 20    # what the service says
g15-stats --find                 # which display is found
g15-stats --preview              # all pages in the terminal, no display needed
```

## Development

```
python3 -m unittest discover tests
```

The picture format is described at the top of `g15-stats`. Thanks to
[LCDproc](https://github.com/lcdproc/lcdproc) and the kernel's `hid-lg-g15`,
which document the display and the buttons. The fonts in `g15_fonts.py` are 5x7
and 6x10 from X11's misc-fixed, which are in the public domain.

This project is not affiliated with Logitech.

## License

[MIT](LICENSE)
