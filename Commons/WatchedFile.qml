import Quickshell.Io

FileView {
  watchChanges: true
  onFileChanged: reload()
  readonly property string text: this.data().toString()
}
