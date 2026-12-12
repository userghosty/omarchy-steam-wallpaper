# Testing

From the project directory, run:

```bash
python -m unittest discover -s tests -v
python -m compileall -q core plugin.py
omarchy plugin validate .
```

The automated tests use temporary directories and simulated processes; they do not require a Steam account and must not change the desktop wallpaper. QML syntax can be checked with `qmlformat BarWidget.qml` and `qmlformat ui/components/DownloadStatus.qml` without writing their output to the source files.

Before a release, also check the interface in Omarchy, a clean installation, SteamCMD sign-in and downloading, and applying and restoring both videos and scenes. These manual checks require a suitable Omarchy environment and Steam account; they are not covered by the automated suite.
