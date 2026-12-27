import QtQuick
import QtQuick.Controls as Controls
import qs.Commons as Commons

Controls.ComboBox {
  id: root
  property bool showLabel: false
  property var options: []
  property var value
  signal changed(var choice)
  model: options.map(o => typeof o === "string" ? {value:o, label:o} : o)
  textRole: "label"
  valueRole: "value"
  currentIndex: model.findIndex(o => String(o.value) === String(root.value))
  onActivated: index => changed(model[index].value)
  palette.button: "#30354a"
  palette.buttonText: Commons.Color.foreground
}
