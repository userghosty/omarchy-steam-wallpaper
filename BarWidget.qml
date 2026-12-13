import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "ui/components" as Components

BarWidget {
  id: root
  moduleName: "kaba4ok.live-wallpaper"
  implicitWidth: icon.implicitWidth
  implicitHeight: icon.implicitHeight

  readonly property string backgroundDir: Quickshell.env("HOME") + "/.local/state/omarchy/current"
  readonly property string script: decodeURIComponent(String(Qt.resolvedUrl("plugin.py")).replace(/^file:\/\//, ""))
  property bool popupOpen: false
  property string missingDependencies: ""
  property string activeId: ""
  property string applyMessage: ""
  property bool listFailed: false
  property bool listRefreshPending: false
  property bool listRefreshInFlight: false
  property string listError: "libraryError"
  property var wallpapers: []
  property bool online: false
  property var results: []
  property int page: 1
  property string searchTerm: ""
  property bool catalogFailed: false
  property bool catalogPartial: false
  property bool openedStore: false
  property string downloadId: ""
  property string downloadMessage: ""
  property bool downloadFailed: false
  property bool downloadNeedsSignin: false
  property string steamSessionStamp: ""
  readonly property var catalogRows: results.map(item => {
    const local = wallpapers.find(entry => entry.workshopId === item.workshopId)
    return { workshopId: item.workshopId, title: item.title, thumb: item.thumb,
      remote: true, downloaded: !!local, kind: local ? local.kind : "" }
  })
  readonly property string linkId: workshopId(link.text)
  readonly property var matchingItem: wallpapers.find(item => item.workshopId === linkId)

  function isUnsupported(item) {
    return !!item && (!item.remote || item.downloaded) && item.kind !== "video" && item.kind !== "scene"
  }

  function workshopId(value) {
    const input = value.trim()
    if (/^[0-9]{1,20}$/.test(input)) return input
    const match = input.match(/^https:\/\/steamcommunity\.com\/(?:sharedfiles|workshop)\/filedetails\/?\?([^#]+)(?:#.*)?$/i)
    if (!match) return ""
    const id = match[1].match(/(?:^|&)id=([0-9]{1,20})(?:&|$)/)
    return id ? id[1] : ""
  }

  function close() { popupOpen = false }

  function refreshLibrary() {
    if (listRefreshInFlight || listProc.running) listRefreshPending = true
    else {
      listRefreshInFlight = true
      listProc.running = true
    }
  }

  function run(action, id) {
    if (applyProc.running) return
    applyMessage = ""
    applyProc.command = ["python", script, action]
    if (id) applyProc.command = ["python", script, action, id]
    applyProc.running = true
  }

  function browse(query, targetPage) {
    if (catalogProc.running) return
    searchTerm = query.trim()
    page = targetPage
    results = []
    openedStore = false
    catalogFailed = false
    catalogPartial = false
    gallery.positionViewAtBeginning()
    catalogProc.command = ["python", script, "catalog", searchTerm, String(page)]
    catalogProc.running = true
  }

  function showCatalog(value) {
    if (online === value) return
    online = value
    openedStore = false
    gallery.positionViewAtBeginning()
    if (online && !results.length) browse(search.text, 1)
    if (!online) refreshLibrary()
  }

  function download(id) {
    if (!/^[0-9]{1,20}$/.test(id) || downloadProc.running) return
    openedStore = false
    downloadFailed = false
    downloadNeedsSignin = false
    downloadId = id
    downloadMessage = "checkingLicense"
    downloadProc.command = ["python", script, "download", id]
    downloadProc.running = true
  }

  function signIntoSteam() {
    Quickshell.execDetached(["omarchy", "launch", "terminal", "-e", "python", script, "steam-signin"])
    close()
  }

  function openSteam(id) {
    if (!/^[0-9]{1,20}$/.test(id)) return
    Quickshell.execDetached(["steam", "steam://url/CommunityFilePage/" + id])
    openedStore = true
    close()
  }

  function useLink() {
    if (!linkId || listProc.running || listFailed || applyProc.running || isUnsupported(matchingItem)) return
    if (matchingItem) {
      run("apply", linkId)
    } else {
      download(linkId)
    }
  }

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  WidgetButton {
    id: icon
    anchors.fill: parent
    bar: root.bar
    text: "󰋩"
    active: root.activeId !== ""
    dimmed: !active
    pressFeedbackButtons: Qt.LeftButton | Qt.RightButton
    tooltipText: strings.t(root.applyMessage || "tooltip")
    onPressed: function(button) {
      if (button === Qt.LeftButton) root.run("toggle", "")
      if (button === Qt.RightButton) {
        root.popupOpen = !root.popupOpen
        if (root.popupOpen) {
          dependenciesProc.running = true
          root.refreshLibrary()
          steamSessionProc.running = true
          statusProc.running = true
          if (root.online && !root.results.length) root.browse(search.text, 1)
        }
      }
    }
  }

  KeyboardPanel {
    id: panel
    anchorItem: root
    owner: root
    bar: root.bar
    open: root.popupOpen
    contentWidth: fittedContentWidth(Style.space(390))
    contentHeight: fittedContentHeight(body.implicitHeight)

    ColumnLayout {
      id: body
      width: parent.width
      spacing: Style.space(8)

      Text {
        textFormat: Text.PlainText
        text: "Steam Workshop"
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.subtitle
        font.bold: true
      }

      RowLayout {
        Layout.fillWidth: true
        spacing: Style.space(5)

        Button {
          text: strings.t("downloaded")
          selected: !root.online
          focusable: true
          onClicked: root.showCatalog(false)
        }

        Button {
          text: strings.t("catalog")
          selected: root.online
          focusable: true
          onClicked: root.showCatalog(true)
        }

        Item { Layout.fillWidth: true }

        Button {
          text: strings.t("refresh")
          focusable: true
          enabled: root.online ? !catalogProc.running : !listProc.running
          onClicked: {
            if (root.online) {
              root.refreshLibrary()
              root.browse(root.searchTerm, root.page)
            } else {
              root.refreshLibrary()
            }
          }
        }
      }

      RowLayout {
        Layout.fillWidth: true
        spacing: Style.space(5)

        Rectangle {
          Layout.fillWidth: true
          Layout.preferredHeight: submit.implicitHeight
          radius: Style.cornerRadius
          color: "transparent"
          border.color: link.activeFocus ? Commons.Color.accent : Commons.Color.muted

          Text {
            anchors.fill: link
            verticalAlignment: Text.AlignVCenter
            textFormat: Text.PlainText
            visible: link.text === ""
            text: strings.t("paste")
            color: Commons.Color.muted
            font: link.font
            elide: Text.ElideRight
          }

          TextInput {
            id: link
            anchors.fill: parent
            anchors.margins: Style.space(7)
            selectByMouse: true
            verticalAlignment: TextInput.AlignVCenter
            color: Commons.Color.popups.text
            selectionColor: Commons.Color.accent
            font.family: Style.font.family
            font.pixelSize: Style.font.body
            maximumLength: 300
            clip: true
            onAccepted: root.useLink()
          }
        }

        Button {
          id: submit
          text: strings.t(root.isUnsupported(root.matchingItem) ? "unsupportedShort" : root.matchingItem ? "apply" : "download")
          bordered: true
          focusable: true
          enabled: root.linkId !== "" && !root.isUnsupported(root.matchingItem) && !listProc.running && !root.listFailed && !applyProc.running
            && (root.matchingItem || !downloadProc.running)
          onClicked: root.useLink()
        }
      }

      RowLayout {
        visible: root.online
        Layout.fillWidth: true
        spacing: Style.space(5)

        Rectangle {
          Layout.fillWidth: true
          Layout.preferredHeight: findButton.implicitHeight
          radius: Style.cornerRadius
          color: "transparent"
          border.color: search.activeFocus ? Commons.Color.accent : Commons.Color.muted

          Text {
            anchors.fill: search
            verticalAlignment: Text.AlignVCenter
            textFormat: Text.PlainText
            visible: search.text === ""
            text: strings.t("query")
            color: Commons.Color.muted
            font: search.font
            elide: Text.ElideRight
          }

          TextInput {
            id: search
            anchors.fill: parent
            anchors.margins: Style.space(7)
            selectByMouse: true
            verticalAlignment: TextInput.AlignVCenter
            color: Commons.Color.popups.text
            selectionColor: Commons.Color.accent
            font.family: Style.font.family
            font.pixelSize: Style.font.body
            maximumLength: 100
            clip: true
            onAccepted: root.browse(text, 1)
          }
        }

        Button {
          id: findButton
          text: strings.t("find")
          bordered: true
          focusable: true
          enabled: !catalogProc.running
          onClicked: root.browse(search.text, 1)
        }
      }

      ListView {
        id: gallery
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(contentHeight, Style.space(294))
        spacing: Style.space(3)
        clip: true
        model: root.online ? root.catalogRows : root.wallpapers

        delegate: Item {
          required property var modelData
          width: gallery.width
          height: Style.space(46)

          Button {
            anchors.fill: parent
            selected: modelData.workshopId === root.activeId
            bordered: true
            enabled: !root.isUnsupported(modelData) && !applyProc.running && (!modelData.remote || modelData.downloaded || !downloadProc.running)
            onClicked: {
              if (modelData.remote && !modelData.downloaded) root.download(modelData.workshopId)
              else root.run("apply", modelData.workshopId)
            }
          }

          RowLayout {
            anchors.fill: parent
            anchors.margins: Style.space(4)
            spacing: Style.space(8)

            Image {
              Layout.preferredWidth: Style.space(64)
              Layout.fillHeight: true
              source: !modelData.thumb ? "" : modelData.remote ? modelData.thumb : Util.fileUrl(modelData.thumb)
              sourceSize.width: 144
              fillMode: Image.PreserveAspectCrop
              asynchronous: true
            }

            Text {
              Layout.fillWidth: true
              textFormat: Text.PlainText
              elide: Text.ElideRight
              text: modelData.title
              color: Commons.Color.popups.text
              font.family: Style.font.family
              font.pixelSize: Style.font.body
            }

            Text {
              textFormat: Text.PlainText
              text: strings.t(downloadProc.running && modelData.workshopId === root.downloadId ? root.downloadMessage
                : root.isUnsupported(modelData) ? "unsupportedShort"
                : modelData.workshopId === root.activeId ? "playing"
                : modelData.remote && !modelData.downloaded ? "download" : "apply")
              color: Commons.Color.accent
              font.family: Style.font.family
              font.pixelSize: Style.font.body
            }
          }
        }
      }

      RowLayout {
        visible: root.online
        Layout.fillWidth: true

        Button {
          text: strings.t("previous")
          focusable: true
          enabled: root.page > 1 && !catalogProc.running
          onClicked: root.browse(root.searchTerm, root.page - 1)
        }

        Text {
          Layout.fillWidth: true
          horizontalAlignment: Text.AlignHCenter
          textFormat: Text.PlainText
          text: Commons.I18n.formatNumber(root.page)
          color: Commons.Color.muted
          font.family: Style.font.family
          font.pixelSize: Style.font.body
        }

        Button {
          text: strings.t("next")
          focusable: true
          enabled: root.page < 100 && root.results.length > 0 && !catalogProc.running
          onClicked: root.browse(root.searchTerm, root.page + 1)
        }
      }

      Components.DownloadStatus {
        Layout.fillWidth: true
        message: root.downloadMessage ? strings.t(root.downloadMessage) : ""
        failed: root.downloadFailed
        actionVisible: root.downloadNeedsSignin || root.downloadMessage === "downloadError" || root.downloadMessage === "steamcmdMissing"
        actionLabel: strings.t(root.downloadNeedsSignin ? "steamSignin" : "openSteam")
        onActionTriggered: {
          if (root.downloadNeedsSignin) root.signIntoSteam()
          else root.openSteam(root.downloadId)
        }
      }

      Text {
        Layout.fillWidth: true
        visible: root.online && root.catalogPartial && !catalogProc.running
        text: strings.t("catalogPartial")
        textFormat: Text.PlainText
        color: Commons.Color.warning
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        wrapMode: Text.Wrap
      }

      Text {
        Layout.fillWidth: true
        visible: root.missingDependencies !== ""
        text: strings.t("missingDependencies") + " " + root.missingDependencies
        textFormat: Text.PlainText
        color: Commons.Color.warning
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        wrapMode: Text.Wrap
      }

      Text {
        readonly property string message: root.applyMessage || (applyProc.running ? "switching"
          : root.openedStore ? "subscribe" : root.online
          ? (catalogProc.running ? "catalogLoading" : root.catalogFailed ? "catalogError" : !root.results.length ? "noResults" : "")
          : (listProc.running ? "loading" : root.listFailed ? root.listError : !root.wallpapers.length ? "empty" : ""))
        Layout.fillWidth: true
        visible: message !== ""
        text: message ? strings.t(message) : ""
        textFormat: Text.PlainText
        color: root.applyMessage || root.listFailed || root.catalogFailed ? Commons.Color.warning : Commons.Color.muted
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        wrapMode: Text.Wrap
      }
    }
  }

  Process {
    id: dependenciesProc
    command: ["/bin/sh", "-c", 'if command -v python >/dev/null 2>&1; then exec python "$1" dependencies; else printf "%s\\n" python; fi', "steam-wallpaper", root.script]
    stdout: StdioCollector {
      onStreamFinished: root.missingDependencies = text.trim().split(/\s+/).filter(Boolean).join(", ")
    }
  }

  Process {
    id: listProc
    command: ["python", root.script, "list"]
    stdout: StdioCollector { id: listOut }
    onExited: function(code) {
      root.listRefreshInFlight = false
      root.listFailed = code !== 0
      root.listError = code === 9 ? "configError" : "libraryError"
      if (!root.listFailed) {
        try {
          root.wallpapers = JSON.parse(listOut.text)
        } catch (_) {
          root.listFailed = true
        }
      }
      if (root.listRefreshPending) {
        root.listRefreshPending = false
        listRefreshTimer.restart()
      }
    }
  }

  Timer {
    id: listRefreshTimer
    interval: 50
    onTriggered: root.refreshLibrary()
  }

  Process {
    id: catalogProc
    stdout: StdioCollector { id: catalogOut }
    stderr: StdioCollector { id: catalogErr }
    onExited: function(code) {
      root.catalogFailed = code !== 0
      if (root.catalogFailed) return
      root.catalogPartial = catalogErr.text.split(/\r?\n/).includes("CATALOG_PARTIAL")
      try {
        root.results = JSON.parse(catalogOut.text)
      } catch (_) {
        root.catalogFailed = true
      }
    }
  }

  Process {
    id: steamSessionProc
    running: true
    command: ["python", root.script, "steam-session"]
    stdout: StdioCollector {
      onStreamFinished: {
        const stamp = text.trim()
        if (stamp && stamp !== root.steamSessionStamp && root.downloadNeedsSignin) {
          root.downloadNeedsSignin = false
          root.downloadFailed = false
          root.downloadMessage = "licenseReady"
        }
        root.steamSessionStamp = stamp
      }
    }
  }

  Process {
    id: downloadProc
    stdout: SplitParser {
      onRead: function(line) {
        if (line === "license-verified") root.downloadMessage = "downloading"
      }
    }
    onExited: function(code) {
      const messages = ["downloadedOk", "downloadError", "unsupported", "signinNeeded", "noLicense", "steamcmdMissing", "downloadError", "downloadError", "steamcmdBusy", "configError"]
      root.downloadFailed = code !== 0
      root.downloadNeedsSignin = code === 3 || code === 4
      root.downloadMessage = messages[code] || "downloadError"
      if (code === 0 || code === 2) root.refreshLibrary()
      if (!root.popupOpen)
        Quickshell.execDetached(["omarchy-notification-send", "Steam Workshop", strings.t(root.downloadMessage)])
    }
  }

  Process {
    id: statusProc
    running: true
    command: ["python", root.script, "status"]
    stdout: StdioCollector {
      onStreamFinished: root.activeId = text.trim()
    }
    onExited: function(code) {
      if (code !== 0) root.activeId = ""
    }
  }

  Timer {
    interval: 10000
    repeat: true
    running: root.activeId !== ""
    onTriggered: {
      if (!statusProc.running && !applyProc.running) statusProc.running = true
    }
  }

  Process {
    id: applyProc
    onExited: function(code) {
      root.applyMessage = code === 0 ? "" : code === 2 ? "unsupported"
        : code === 6 ? "rendererMissing" : code === 7 ? "chooseWallpaper" : code === 9 ? "configError" : "error"
      statusProc.running = true
      if (root.applyMessage && !root.popupOpen)
        Quickshell.execDetached(["omarchy-notification-send", "Steam Workshop", strings.t(root.applyMessage)])
    }
  }

  Process {
    id: backgroundWatcher
    running: true
    command: ["inotifywait", "-qm", "-e", "moved_to,create", "--format", "%f", root.backgroundDir]
    stdout: SplitParser {
      onRead: function(filename) {
        if (filename === "background" && !applyProc.running) statusProc.running = true
      }
    }
  }

  Timer {
    interval: 30000
    repeat: true
    running: true
    onTriggered: {
      if (!backgroundWatcher.running) {
        backgroundWatcher.running = true
        if (!statusProc.running && !applyProc.running) statusProc.running = true
      }
    }
  }
}
