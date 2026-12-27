// Disposable two-screen comparison only. Keep both outputs attached for the
// entire run.
#include <QGuiApplication>
#include <QQmlApplicationEngine>
#include <QMediaPlayer>
#include <QVideoSink>
#include <QVideoFrame>
#include <QQuickWindow>
#include <QScreen>
int main(int argc, char **argv) {
  QGuiApplication app(argc, argv);
  if (argc != 3 ||
      (QString(argv[2]) != "shared" && QString(argv[2]) != "separate") ||
      app.screens().size() != 2) {
    qWarning() << "Use two isolated outputs and pass an absolute clip path and "
                  "shared or separate";
    return 1;
  }
  int frames = 0;
  QQmlApplicationEngine engine;
  QList<QVideoSink *> sinks;
  for (auto *s : app.screens()) {
    int before = engine.rootObjects().size();
    engine.loadData(R"(import QtQuick
import QtMultimedia
Window { VideoOutput { objectName:"out"; anchors.fill: parent; fillMode: VideoOutput.PreserveAspectCrop } })");
    if (engine.rootObjects().size() != before + 1)
      return 1;
    auto *win = qobject_cast<QQuickWindow *>(engine.rootObjects().last());
    if (!win)
      return 1;
    win->setScreen(s);
    win->setGeometry(s->geometry());
    win->showFullScreen();
    auto *output = win->findChild<QObject *>("out");
    if (!output)
      return 1;
    sinks << output->property("videoSink").value<QVideoSink *>();
    if (!sinks.last())
      return 1;
  }
  bool shared = QString(argv[2]) == "shared";
  for (int i = 0; i < (shared ? 1 : sinks.size()); ++i) {
    auto *player = new QMediaPlayer(&engine);
    player->setVideoSink(sinks[i]);
    player->setLoops(QMediaPlayer::Infinite);
    player->setSource(QUrl::fromLocalFile(argv[1]));
    QObject::connect(sinks[i], &QVideoSink::videoFrameChanged, player,
                     [shared, sinks, i, &frames](const QVideoFrame &f) {
                       if (!f.isValid())
                         return;
                       if (i == 0 && ++frames % 30 == 0)
                         qInfo() << "frame" << frames << f.size();
                       if (shared)
                         for (int j = 1; j < sinks.size(); ++j)
                           sinks[j]->setVideoFrame(f);
                     });
    player->play();
  }
  return app.exec();
}
