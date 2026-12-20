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
  property var schedule: ({})
  property var wallpapers: []
  signal scheduleRequested(var args)
  property bool scheduling: false
  property string scheduleKind: "wallpaper"
  property var playlist: ({})
  property string mode: "ordered"
  property string minutes: "5"
  signal playlistRequested(var args)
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
    scheduling = false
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
          text: root.strings.t(root.itemId ? "manageMembership" : root.scheduling ? "scheduleTitle" : "collections")
          color: Commons.Color.foreground
          font.bold: true
          font.pixelSize: root.typeScale.title
        }
        Button {
          visible: !root.itemId
          text: root.strings.t(root.scheduling ? "collections" : "scheduleTitle")
          onClicked: root.scheduling = !root.scheduling
        }
        Button { text: "×"; onClicked: root.visible = false }
      }
      RowLayout {
        visible: !root.scheduling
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
        visible: !root.scheduling && (root.failed || (!root.groups.length && !root.busy))
        text: root.strings.t(root.failed ? "collectionsError" : "collectionsEmpty")
        color: root.failed ? Commons.Color.warning : Commons.Color.muted
        wrapMode: Text.Wrap
      }
      RowLayout {
        visible: !root.itemId && !root.scheduling
        Text {
          Layout.fillWidth: true
          color: Commons.Color.foreground
          text: root.playlist.name ? root.strings.t("playlistActive").arg(root.playlist.name) : root.strings.t("playlistOff")
          elide: Text.ElideRight
        }
        Dropdown {
          showLabel: false
          Layout.preferredWidth: 130
          value: root.mode
          options: [{value:"ordered",label:root.strings.t("playlistOrdered")}, {value:"random",label:root.strings.t("playlistRandom")}]
          onChanged: v => root.mode = v
        }
        Dropdown {
          showLabel: false
          Layout.preferredWidth: 80
          value: root.minutes
          options: ["1","5","15","30","60"].map(v => ({value:v,label:v+" min"}))
          onChanged: v => root.minutes = v
        }
        Button {
          visible: !!root.playlist.name
          text: root.strings.t("playlistStop")
          onClicked: root.playlistRequested(["off"])
        }
      }
      RowLayout {
        visible: root.scheduling
        Layout.fillWidth: true
        Button {
          text: root.strings.t(root.schedule.enabled ? "scheduleDisable" : "scheduleEnable")
          onClicked: root.scheduleRequested([root.schedule.enabled ? "off" : "on"])
        }
        Controls.TextField {
          id: timeField
          placeholderText: "HH:mm"
          text: "08:00"
          Layout.preferredWidth: 85
          maximumLength: 5
        }
        Dropdown {
          showLabel: false
          Layout.fillWidth: true
          value: root.scheduleKind
          options: [{value:"wallpaper",label:root.strings.t("scheduleWallpaper")},{value:"collection",label:root.strings.t("collections")}]
          onChanged: v => { root.scheduleKind = v }
        }
      }
      RowLayout {
        visible: root.scheduling
        Layout.fillWidth: true
        Controls.ComboBox {
          id: targets
          Layout.fillWidth: true
          textRole: "label"
          valueRole: "value"
          model: root.scheduleKind === "collection"
            ? root.groups.filter(g => g.ids.length).map(g => ({value:g.name,label:g.name}))
            : root.wallpapers.filter(w => !w.missing && ["scene","video"].includes(w.kind)).map(w => ({value:w.workshopId,label:w.title}))
        }
        Button {
          text: root.strings.t("save")
          enabled: targets.currentIndex >= 0 && /^(?:[01][0-9]|2[0-3]):[0-5][0-9]$/.test(timeField.text)
          onClicked: root.scheduleRequested(["set",timeField.text,root.scheduleKind,targets.currentValue])
        }
      }
      ListView {
        visible: root.scheduling
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        model: Object.keys(root.schedule.entries || {}).sort()
        delegate: RowLayout {
          id: scheduleRow
          required property string modelData
          width: parent ? parent.width : 0
          Text {
            Layout.fillWidth: true
            color: Commons.Color.foreground
            readonly property var entry: root.schedule.entries?.[scheduleRow.modelData]
            text: entry ? scheduleRow.modelData + " · " + (entry.kind === "wallpaper"
              ? root.wallpapers.find(w => w.workshopId === entry.target)?.title || entry.target : entry.target) : ""
            textFormat: Text.PlainText
            elide: Text.ElideRight
          }
          Button {
            text: "×"
            onClicked: root.scheduleRequested(["remove",scheduleRow.modelData])
          }
        }
      }
      ListView {
        visible: !root.scheduling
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
            enabled: !root.busy && row.modelData.ids.length > 0
            text: "▶"
            tooltipText: root.strings.t("playlistStart")
            onClicked: root.playlistRequested([row.modelData.name, root.mode, root.minutes])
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
