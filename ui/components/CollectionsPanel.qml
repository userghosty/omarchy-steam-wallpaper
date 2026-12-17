pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import qs.Commons as Commons
import qs.Ui

Rectangle {
  id: root
  color: Commons.Util.alpha(Commons.Color.background, 0.78)
  visible: false
  property var groups: []
  readonly property var typeScale: Commons.Style.font
  property bool busy: false
  property bool failed: false
  property string itemId: ""
  property string confirming: ""
  signal requested(var args)
  signal selected(string name)

  function show(key) {
    itemId = key
    confirming = ""
    nameField.clear()
    visible = true
    requested([])
  }

  function create() {
    const name = nameField.text.trim()
    if (!name || busy) return
    requested(itemId ? ["create", name, itemId] : ["create", name])
  }

  required property PluginStrings strings
  MouseArea { anchors.fill: parent; onClicked: root.visible = false }

  Rectangle {
    anchors.centerIn: parent
    width: Math.min(parent.width - 32, Commons.Style.space(520))
    height: Math.min(parent.height - 32, Commons.Style.space(430))
    color: Commons.Color.background
    border.color: Qt.alpha(Commons.Color.foreground, 0.25)
    radius: Commons.Style.cornerRadius
    MouseArea { anchors.fill: parent }

    ColumnLayout {
      anchors.fill: parent
      anchors.margins: Commons.Style.space(18)
      spacing: Commons.Style.space(10)
      RowLayout {
        Text {
          Layout.fillWidth: true
          text: root.strings.t(root.itemId ? "manageMembership" : "collections")
          color: Commons.Color.foreground
          font.bold: true
          font.pixelSize: root.typeScale.title
        }
        Button { text: "×"; onClicked: root.visible = false }
      }
      RowLayout {
        Controls.TextField {
          id: nameField
          Layout.fillWidth: true
          maximumLength: 48
          placeholderText: root.strings.t("collectionName")
          placeholderTextColor: Commons.Color.muted
          color: Commons.Color.foreground
          background: Rectangle {
            color: Qt.alpha(Commons.Color.foreground, 0.06)
            radius: Commons.Style.cornerRadius
            border.color: nameField.activeFocus ? Commons.Color.accent : Commons.Color.muted
          }
          onAccepted: root.create()
        }
        Button {
          text: root.strings.t(root.itemId ? "createAndAdd" : "createCollection")
          bordered: true
          enabled: !root.busy && nameField.text.trim() !== ""
          onClicked: root.create()
        }
      }
      Text {
        Layout.fillWidth: true
        visible: root.failed || (!root.groups.length && !root.busy)
        text: root.strings.t(root.failed ? "collectionsError" : "collectionsEmpty")
        color: root.failed ? Commons.Color.warning : Commons.Color.muted
        wrapMode: Text.Wrap
      }
      ListView {
        id: list
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        model: root.groups
        spacing: Commons.Style.space(6)
        Controls.ScrollBar.vertical: Controls.ScrollBar {}
        delegate: RowLayout {
          required property var modelData
          readonly property bool included: modelData.ids.includes(root.itemId)
          readonly property bool deleting: root.confirming === modelData.name
          id: row
          width: list.width - Commons.Style.space(14)
          Text {
            Layout.fillWidth: true
            text: row.modelData.name + " (" + row.modelData.ids.length + ")"
            textFormat: Text.PlainText
            elide: Text.ElideRight
            color: row.included ? Commons.Color.accent : Commons.Color.foreground
            font.pixelSize: root.typeScale.body
          }
          Button {
            text: root.strings.t(root.itemId ? (row.included ? "collectionRemove" : "collectionAdd")
              : row.deleting ? "cancel" : "openCollection")
            enabled: !root.busy
            bordered: true
            onClicked: {
              if (root.itemId) root.requested([row.included ? "remove" : "add", row.modelData.name, root.itemId])
              else if (row.deleting) root.confirming = ""
              else {
                root.selected(row.modelData.name)
                root.visible = false
              }
            }
          }
          Button {
            visible: !root.itemId
            enabled: !root.busy
            text: root.strings.t(row.deleting ? "confirmCollectionDelete" : "deleteCollection")
            foreground: row.deleting ? Commons.Color.warning : Commons.Color.foreground
            onClicked: {
              if (row.deleting) root.requested(["delete", row.modelData.name])
              else root.confirming = row.modelData.name
            }
          }
        }
      }
    }
  }

  onGroupsChanged: {
    confirming = ""
    nameField.clear()
  }
}
