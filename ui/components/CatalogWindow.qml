pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import QtQuick.Dialogs as Dialogs
import Quickshell
import qs.Commons as Commons
import qs.Ui

FloatingWindow {
  id: root
  property bool standalone: false
  signal toggleRequested()
  signal removalRequested(string key, string token)
  property bool removalBusy: false
  property var removalInfo: null
  property string removalKey: ""

  function showRemoval(key, info) {
    removalKey = key
    removalInfo = info
    removalDialog.open()
  }

  Controls.Dialog {
    id: removalDialog
    anchors.centerIn: parent
    modal: true
    width: Math.min(420, root.width - 24)
    title: root.translations.t("removeWorkshop")
    contentItem: ColumnLayout {
      Controls.Label {
        Layout.fillWidth: true
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        text: root.removalInfo ? root.translations.t("removeWorkshopConfirm")
          .arg(root.removalInfo.title).arg(Number(root.removalInfo.bytes).toLocaleString(Qt.locale(), "f", 0))
          : root.translations.t("removeWorkshopFailed")
      }
      RowLayout {
        Layout.alignment: Qt.AlignRight
        Controls.Button {
          text: root.translations.t("cancel")
          onClicked: removalDialog.close()
        }
        Controls.Button {
          visible: !!root.removalInfo
          enabled: !root.removalBusy && !root.downloading && !root.applying && !root.videoBusy
          text: root.translations.t("deleteCollection")
          onClicked: {
            removalDialog.close()
            root.removalRequested(root.removalKey, root.removalInfo.token)
          }
        }
      }
    }
  }
  title: "Steam Workshop Wallpaper"
  color: Commons.Color.background
  property bool monitorLayoutActive: false
  signal monitorLayoutRequested(var layout)
  property var ownerScreen: null
  property var themeBinding: ({})
  property bool themeBindingBusy: false
  signal themeBindingRequested(var args)
  property var schedule: ({})
  signal scheduleRequested(var args)
  property var playlist: ({})
  signal playlistRequested(var args)
  property var groups: []
  property bool groupsBusy: false
  property bool groupsFailed: false
  property string selection: ""
  readonly property var group: groups.find(entry => entry.name === selection)
  signal groupsRequested(var args)
  onGroupChanged: if (!group) selection = ""
  onSelectionChanged: resetScroll()

  onVisibleChanged: {
    if (!visible) {
      monitorLayout.hide()
      viewer.hide()
      benchmark.hide()
      settings.hide()
      optimizer.hide()
      editor.hide()
      renameDialog.hide()
      wallpaperSettings.hide()
      collectionsPanel.visible = false
    }
  }

  PreviewWindow {
    id: viewer
    title: root.title
    strings: root.translations
  }

  // Keep the filters and a usable gallery on small or fractionally scaled displays.
  readonly property real contentScale: Math.min(translations.uiScale,
      implicitWidth / Commons.Style.space(920), implicitHeight / Commons.Style.space(480))
  implicitWidth: Math.min(Math.round(Commons.Style.space(1100) * translations.uiScale), ownerScreen ? ownerScreen.width - Commons.Style.space(36) : Infinity)
  implicitHeight: Math.min(Math.round(Commons.Style.space(760) * translations.uiScale), ownerScreen ? ownerScreen.height - Commons.Style.space(72) : Infinity)
  // Hyprland floats fixed-size windows without a user window rule.
  minimumSize: Qt.size(implicitWidth, implicitHeight)
  maximumSize: minimumSize

  property bool settingsBusy: false
  property var sceneOptions: ({})
  property var profileBefore: null
  property bool renderConfigured: false
  property string renderFps: "30"
  property string previewMode: "always"
  property string mouseScroll: "1"
  property string touchpadScroll: "1"
  signal scrollSettingsRequested(string mouse, string touchpad)
  signal scaleRequested(string percent)
  signal previewModeRequested(string mode)
  property string renderQuality: "full"
  property bool online: true
  property string typeFilter: "all"
  property string ratingFilter: "all"
  property string genreFilter: "all"
  property string resolutionFilter: "all"
  property string catalogSort: "week"
  property var wallpapers: []
  property var favorites: []
  property bool favoritesOnly: false
  property bool personalOnly: false
  property string optimizationMessage: ""
  property string optimizedId: ""
  property bool videoBusy: false
  property bool historyOnly: false
  property var historyIds: []
  property bool favoritesBusy: false
  property var catalogRows: []
  property int page: 1
  property string activeId: ""
  property bool applying: false
  property string applyId: ""
  property string applyStage: ""
  property string applyProgress: ""
  // Quickshell can load the widget and catalog under separate QML module URLs.
  required property var storage
  property var diagnostics: ({})
  property bool checkingTools: false
  signal checkTools()
  signal setupRequested()
  property bool downloading: false
  property var jobs: []
  property bool queuePaused: false
  readonly property var queuedIds: jobs.map(job => job.itemId)
  signal removeJobRequested(string itemId)
  signal retryRequested()
  signal clearWaitingRequested()

  function downloadLabel(itemId) {
    if (queuedIds.includes(itemId)) return "queued"
    return jobs.length ? "enqueue" : "download"
  }
  property string downloadId: ""
  property string downloadProgress: ""
  property string downloadMessage: ""
  property bool downloadFailed: false
  property bool downloadNeedsSignin: false
  property bool libraryBusy: false
  property bool libraryFailed: false
  property bool catalogBusy: false
  property bool catalogPartial: false
  property string missingDependencies: ""
  property var resources: ({})
  property string statusMessage: ""
  property bool statusWarning: false

  signal playbackRequested(var data)
  signal closeRequested()
  signal cancelRequested()
  signal tabRequested(bool online)
  signal favoritesTabRequested()
  signal personalTabRequested()
  signal videoRequested(string action, string value)
  signal historyTabRequested()
  signal favoriteRequested(string id)
  signal filtersRequested(string kind, string rating)
  signal extraFiltersRequested(string genre, string resolution)
  signal searchRequested(string query)
  signal pageRequested(int page)
  signal sortRequested(string sort)
  signal refreshRequested()
  signal itemRequested(string id, bool local)
  signal openSteamRequested(string id)
  signal signinRequested()

  readonly property var typeScale: Commons.Style.font
  readonly property var palette: Commons.Color.popups

  property string catalogInput: ""
  property string libraryInput: ""
  readonly property string query: (online ? catalogInput : libraryInput).trim()
  readonly property string linkId: personalOnly || group ? "" : workshopId(query)
  readonly property var matchingItem: wallpapers.find(item => item.workshopId === linkId)
  readonly property var activeItem: wallpapers.find(item => item.workshopId === activeId)
  readonly property var downloaded: wallpapers.filter(item => !item.personal)
  readonly property var libraryRows: group
    ? wallpapers.filter(item => group.ids.includes(item.workshopId))
    : historyOnly
    ? historyIds.map(id => wallpapers.find(item => item.workshopId === id)).filter(item => !!item)
    : personalOnly ? wallpapers.filter(item => item.personal)
    : favoritesOnly ? wallpapers : downloaded
  readonly property var rows: online ? catalogRows : libraryRows.filter(item =>
    (!favoritesOnly || favorites.includes(item.workshopId)) &&
    (typeFilter === "all" || item.kind === typeFilter) &&
    (linkId ? item.workshopId === linkId : [item.title, item.originalTitle].some(t => t && t.toLowerCase().includes(query.toLowerCase()))))

  function workshopId(value) {
    if (/^[0-9]{1,20}$/.test(value)) return value
    const match = value.match(/^https:\/\/steamcommunity\.com\/(?:sharedfiles|workshop)\/filedetails\/?\?([^#]+)(?:#.*)?$/i)
    if (!match) return ""
    const id = match[1].match(/(?:^|&)id=([0-9]{1,20})(?:&|$)/)
    return id ? id[1] : ""
  }

  function isUnsupported(item) {
    return !!item && (!item.remote || item.downloaded) && item.kind !== "video" && item.kind !== "scene"
  }

  function statusText() {
    return root.statusMessage === "cacheCleared"
      ? root.translations.t("cacheCleared").arg(root.storage.cacheFreed)
      : root.statusMessage ? root.translations.t(root.statusMessage) : ""
  }

  function resetScroll() {
    gallery.positionViewAtBeginning()
  }

  function submitSearch() {
    if (!searchButton.enabled) return
    if (linkId) itemRequested(linkId, !!matchingItem)
    else searchRequested(query)
  }

  onOnlineChanged: resetScroll()
  onFavoritesOnlyChanged: resetScroll()
  onHistoryOnlyChanged: resetScroll()
  onPersonalOnlyChanged: resetScroll()

  Dialogs.FileDialog {
    id: videoPicker
    title: root.translations.t("importVideo")
    nameFilters: ["Video (*.mp4 *.webm *.mkv *.MP4 *.WEBM *.MKV)"]
    onAccepted: {
      root.libraryInput = ""
      root.filtersRequested("all", root.ratingFilter)
      root.videoRequested("import-video", selectedFile.toString())
    }
  }

  property int captureProgress: 0
  signal cancelCapture()
  readonly property var captureArgs: [optimizer.resolution, optimizer.rate, optimizer.duration, optimizer.quality]
  signal libraryMetadataChanged()

  MonitorLayoutWindow {
    id: monitorLayout
    strings: root.translations
    script: root.pluginScript
    wallpapers: root.wallpapers
    layoutActive: root.monitorLayoutActive
    onApplyRequested: layout => root.monitorLayoutRequested(layout)
  }
  WallpaperSettingsWindow {
    themeBinding: root.themeBinding
    themeBindingBusy: root.themeBindingBusy
    onThemeBindingRequested: args => root.themeBindingRequested(args)
    id: wallpaperSettings
    strings: root.translations
    script: root.pluginScript
    onSaved: root.libraryMetadataChanged()
  }

  RenameWindow {
    id: renameDialog
    strings: root.translations
    script: root.pluginScript
    onSaved: root.libraryMetadataChanged()
  }

  required property string pluginScript
  property string pendingRecording: ""
  signal trimRequested(string key, int start, int end, int fade)
  onWallpapersChanged: {
    if (!pendingRecording) return
    const item = wallpapers.find(row => row.workshopId === pendingRecording && row.recordingUrl)
    if (item) {
      pendingRecording = ""
      if (visible && !videoBusy) editor.open(item)
    }
  }
  TrimWindow {
    id: editor
    strings: root.translations
    script: root.pluginScript
    onSaveCut: (key, start, end, fade) => root.trimRequested(key, start, end, fade)
  }
  OptimizeWindow {
    id: optimizer
    strings: root.translations
    onChosen: (action, key) => root.videoRequested(action, key)
  }

  readonly property bool benchmarkSwitching: benchmark.switching
  signal benchmarkFinished()
  BenchmarkWindow {
    id: benchmark
    onSwitchingChanged: if (!switching) root.benchmarkFinished()
    onVideoSelected: key => root.itemRequested(key, true)
    canRecord: !!root.activeItem && root.activeItem.kind === "scene" && root.activeId === benchmark.result.item && !root.videoBusy
    onRecordRequested: optimizer.open(root.activeItem)
    strings: root.translations
    script: root.pluginScript
    transientParent: root.contentItem.Window.window
  }

  SettingsWindow {
    id: settings
    strings: root.translations
    transientParent: root.contentItem.Window.window
    busy: root.storage.cacheBusy || root.applying
    overLimit: root.storage.cacheOverLimit
    diagnostics: root.diagnostics
    checkingTools: root.checkingTools
    onCheckTools: root.checkTools()
    sceneStorage: root.storage.sceneStorage
    storageBusy: root.storage.storageBusy || root.videoBusy
    onStorageRequested: token => root.storage.requestStorage(token)
    cacheSize: root.storage.cacheSize
    cacheFiles: root.storage.cacheFiles
    cacheActive: root.storage.cacheActive
    cacheStatus: root.storage.cacheMessage === "cacheCleared" ? root.translations.t("cacheCleared").arg(root.storage.cacheFreed)
      : root.storage.cacheMessage ? root.translations.t(root.storage.cacheMessage) : ""
    canClear: root.storage.cacheFiles > 0 && !root.applying && !root.downloading && !root.storage.cacheBusy
    onClearRequested: if (!root.applying) root.storage.clearCache()
    onSaved: function(fps, quality, options, limit, mode, language, mouse, touchpad, configured, before) {
      if (mouse !== root.mouseScroll || touchpad !== root.touchpadScroll) root.scrollSettingsRequested(mouse, touchpad)
      if (language !== root.translations.preference) root.languageRequested(language)
      if (settings.scaleChoice !== root.translations.scalePercent) root.scaleRequested(settings.scaleChoice)
      if (mode !== root.previewMode) root.previewModeRequested(mode)
      root.storage.setCacheLimit(limit)
      if (fps !== root.renderFps || quality !== root.renderQuality || configured !== root.renderConfigured
          || JSON.stringify(options) !== JSON.stringify(root.sceneOptions)
          || JSON.stringify(before) !== JSON.stringify(root.profileBefore))
        root.playbackRequested({ fps, quality, configured, options, before })
    }
  }

  required property PluginStrings translations
  signal languageRequested(string language)

  Rectangle {
    transformOrigin: Item.TopLeft
    scale: root.contentScale
    width: parent.width / scale
    height: parent.height / scale
    color: root.color

    CollectionsPanel {
      id: collectionsPanel
      strings: root.translations
      anchors.fill: parent
      z: 110
      schedule: root.schedule
      wallpapers: root.wallpapers
      onScheduleRequested: args => root.scheduleRequested(args)
      playlist: root.playlist
      onPlaylistRequested: args => root.playlistRequested(args)
      groups: root.groups
      busy: root.groupsBusy
      failed: root.groupsFailed
      onRequested: args => root.groupsRequested(args)
      onSelected: function(name) {
        root.libraryInput = ""
        root.tabRequested(false)
        root.filtersRequested("all", root.ratingFilter)
        root.selection = name
      }
    }

    Shortcut {
      sequence: "Escape"
      enabled: !viewer.visible
      onActivated: {
        if (collectionsPanel.visible) collectionsPanel.visible = false
        else root.closeRequested()
      }
    }

    Shortcut {
      sequence: "Ctrl+F"
      enabled: !collectionsPanel.visible
      onActivated: search.forceActiveFocus()
    }

    ColumnLayout {
      anchors.fill: parent
      anchors.margins: Commons.Style.space(20)
      spacing: Commons.Style.space(12)

      RowLayout {
        Layout.fillWidth: true
        spacing: Commons.Style.space(10)

        Label {
          text: "󰋩"
          color: Commons.Color.accent
          font.pixelSize: root.typeScale.heading
        }

        Label {
          Layout.fillWidth: true
          text: root.group ? root.title + "  /  " + root.selection : root.title
          elide: Text.ElideRight
          font.pixelSize: root.typeScale.heading
          font.bold: true
        }

        Button {
          text: root.translations.t("setupTitle")
          bordered: true
          onClicked: root.setupRequested()
        }

        Button {
          text: root.translations.t("settings")
          bordered: true
          enabled: !root.settingsBusy && !root.storage.cacheBusy && !root.applying
          onClicked: settings.open(root.renderFps, root.renderQuality, root.sceneOptions, root.storage.cacheLimit, root.previewMode, root.mouseScroll, root.touchpadScroll, root.renderConfigured, root.profileBefore)
        }

        Button {
          text: root.translations.t("monitorLayout")
          bordered: true
          enabled: !root.applying && !root.benchmarkSwitching && !root.videoBusy
          onClicked: monitorLayout.open()
        }

        CatalogTab {
          current: !!root.group
          text: root.translations.t("collections")
          onClicked: collectionsPanel.show("")
        }

        Button {
          text: "×"
          tooltipText: root.translations.t("close")
          focusable: true
          onClicked: root.closeRequested()
        }
      }

      RowLayout {
        Layout.fillWidth: true
        spacing: Commons.Style.space(6)

        CatalogTab {
          text: root.translations.t("catalog")
          current: root.online
          onClicked: { root.selection = ""; root.tabRequested(true) }
        }

        CatalogTab {
          text: root.translations.t("downloadedCount").arg(Commons.I18n.formatNumber(root.downloaded.length))
          current: !root.online && !root.favoritesOnly && !root.historyOnly && !root.personalOnly && !root.group
          onClicked: { root.selection = ""; root.tabRequested(false) }
        }

        CatalogTab {
          text: root.translations.t("favorites")
          current: !root.online && root.favoritesOnly
          onClicked: { root.selection = ""; root.favoritesTabRequested() }
        }

        CatalogTab {
          text: root.translations.t("history")
          current: !root.online && root.historyOnly
          onClicked: { root.selection = ""; root.historyTabRequested() }
        }

        CatalogTab {
          text: root.translations.t("personal")
          current: root.personalOnly
          onClicked: { root.selection = ""; root.personalTabRequested() }
        }

        Controls.TextField {
          id: search
          Layout.fillWidth: true
          text: root.online ? root.catalogInput : root.libraryInput
          placeholderText: root.translations.t(root.online ? "catalogSearch" : "librarySearch")
          placeholderTextColor: Commons.Color.muted
          color: root.palette.text
          selectionColor: Commons.Color.accent
          font.family: root.typeScale.family
          font.pixelSize: root.typeScale.body
          leftPadding: Commons.Style.space(9)
          rightPadding: Commons.Style.space(9)
          implicitHeight: searchButton.implicitHeight
          selectByMouse: true
          maximumLength: 300
          background: Rectangle {
            radius: Commons.Style.cornerRadius
            color: Qt.tint(root.color, Qt.alpha(Commons.Color.foreground, 0.06))
            border.color: search.activeFocus ? Commons.Color.accent : Qt.alpha(Commons.Color.foreground, 0.22)
          }
          onTextEdited: {
            if (root.online) root.catalogInput = text
            else {
              root.libraryInput = text
              root.resetScroll()
            }
          }
          onAccepted: root.submitSearch()
        }

        Button {
          id: searchButton
          text: root.translations.t(!root.linkId ? "find" : root.isUnsupported(root.matchingItem)
            ? "unsupportedShort" : root.matchingItem ? "apply" : root.downloadLabel(root.linkId))
          bordered: true
          focusable: true
          enabled: root.linkId
            ? (!root.online || (root.ratingFilter === "all" && root.genreFilter === "all" && root.resolutionFilter === "all")) && !root.libraryBusy && !root.libraryFailed && !root.applying && !root.settingsBusy
              && !root.isUnsupported(root.matchingItem) && (!!root.matchingItem || !root.queuedIds.includes(root.linkId))
            : root.online && !root.catalogBusy
          onClicked: root.submitSearch()
        }

        Button {
          visible: root.standalone
          text: root.translations.t("togglePlayback")
          enabled: !root.applying
          bordered: true
          onClicked: root.toggleRequested()
        }

        Button {
          iconText: "󰑐"
          tooltipText: root.translations.t("refresh")
          bordered: true
          focusable: true
          enabled: !root.libraryBusy && (!root.online || !root.catalogBusy)
          onClicked: root.refreshRequested()
        }
      }

      Rectangle {
        Layout.fillWidth: true
        implicitHeight: filters.implicitHeight + Commons.Style.space(20)
        radius: Commons.Style.cornerRadius
        color: Commons.Util.alpha(Commons.Color.foreground, 0.035)
        border.width: 1
        border.color: Commons.Util.alpha(Commons.Color.foreground, 0.10)

        ColumnLayout {
          id: filters
          anchors.left: parent.left
          anchors.right: parent.right
          anchors.top: parent.top
          anchors.margins: Commons.Style.space(10)
          spacing: Commons.Style.space(8)

          RowLayout {
            Layout.fillWidth: true
            spacing: Commons.Style.space(5)

            Label { text: root.translations.t("filterType"); color: Commons.Color.muted }
            Repeater {
              model: ["all", "scene", "video"]
              delegate: CatalogTab {
                required property string modelData
                text: root.translations.t("filterType_" + modelData)
                current: root.typeFilter === modelData
                enabled: !root.online || !root.catalogBusy
                onClicked: root.filtersRequested(modelData, root.ratingFilter)
              }
            }
            Item { Layout.fillWidth: true }
            Button {
              visible: root.personalOnly
              text: root.translations.t(root.videoBusy ? "videoBusy" : "importVideo")
              enabled: !root.videoBusy && !root.applying
              bordered: true
              onClicked: videoPicker.open()
            }
            Label { visible: root.online; text: root.translations.t("filterRating"); color: Commons.Color.muted }
            Repeater {
              model: ["all", "everyone", "questionable", "mature"]
              delegate: CatalogTab {
                required property string modelData
                visible: root.online
                text: root.translations.t("filterRating_" + modelData)
                current: root.ratingFilter === modelData
                enabled: !root.catalogBusy
                onClicked: root.filtersRequested(root.typeFilter, modelData)
              }
            }
          }

          RowLayout {
            visible: root.online
            Layout.fillWidth: true
            spacing: Commons.Style.space(8)

            Label { text: root.translations.t("filterGenre"); color: Commons.Color.muted }
            Dropdown {
              Layout.preferredWidth: Commons.Style.space(180)
              showLabel: false
              enabled: !root.catalogBusy
              value: root.genreFilter
              options: ["all", "Anime", "Nature", "Cyberpunk", "Game", "Landscape", "Fantasy", "Abstract", "Animal", "Music", "Sci-Fi", "Relaxing", "Pixel art"].map(value =>
                ({ value: value, label: root.translations.t("genre_" + value) }))
              onChanged: function(value) { root.extraFiltersRequested(value, root.resolutionFilter) }
            }

            Label { text: root.translations.t("filterResolution"); color: Commons.Color.muted }
            Dropdown {
              Layout.preferredWidth: Commons.Style.space(180)
              showLabel: false
              enabled: !root.catalogBusy
              value: root.resolutionFilter
              options: ["all", "1280 x 720", "1920 x 1080", "2560 x 1440", "3840 x 2160", "2560 x 1080", "3440 x 1440", "1080 x 1920", "Dynamic resolution"].map(value =>
                ({ value: value, label: value === "all" ? root.translations.t("filterType_all")
                  : value === "Dynamic resolution" ? root.translations.t("dynamicResolution") : value }))
              onChanged: function(value) { root.extraFiltersRequested(root.genreFilter, value) }
            }
            Label { text: root.translations.t("sortLabel"); color: Commons.Color.muted }
            Dropdown {
              Layout.preferredWidth: Commons.Style.space(175)
              showLabel: false
              enabled: !root.catalogBusy
              value: root.catalogSort
              options: ["day", "week", "month", "year", "recent"].map(v => ({ value: v, label: root.translations.t("sort_" + v) }))
              onChanged: function(v) { root.sortRequested(v) }
            }
            Item { Layout.fillWidth: true }
          }
        }
      }

      Rectangle {
        Layout.fillWidth: true
        visible: root.optimizationMessage !== ""
        implicitHeight: optimizationRow.implicitHeight + Commons.Style.space(16)
        radius: Commons.Style.cornerRadius
        color: Commons.Util.alpha(Commons.Color.foreground, 0.045)
        border.width: 1
        border.color: Commons.Util.alpha(Commons.Color.accent, 0.35)

        RowLayout {
          id: optimizationRow
          anchors.left: parent.left
          anchors.right: parent.right
          anchors.top: parent.top
          anchors.margins: Commons.Style.space(8)
          spacing: Commons.Style.space(8)
          Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: root.optimizationMessage ? root.translations.t(root.optimizationMessage) : ""
          }
          Button {
            visible: root.optimizationMessage === "recordingScene"
            text: root.captureProgress + "%  ·  " + root.translations.t("cancel")
            bordered: true
            onClicked: root.cancelCapture()
          }
          Button {
            visible: root.optimizedId !== "" && root.optimizationMessage === "optimizedReady"
            text: root.translations.t("apply")
            bordered: true
            enabled: !root.applying && !root.videoBusy
            onClicked: root.itemRequested(root.optimizedId, true)
          }
          Button {
            visible: root.optimizationMessage !== "optimizing" && root.optimizationMessage !== "recordingScene"
            text: "×"
            tooltipText: root.translations.t("close")
            onClicked: root.optimizationMessage = ""
          }
        }
      }

      Item {
        Layout.fillWidth: true
        Layout.fillHeight: true

        GridView {
          id: gallery
          anchors.fill: parent
          clip: true
          boundsBehavior: Flickable.StopAtBounds
          readonly property real gap: Commons.Style.space(12)
          readonly property int columns: Math.max(1, Math.min(4, Math.floor(width / Commons.Style.space(290))))
          cellWidth: Math.floor(width / columns)
          readonly property real preferredCellHeight: Math.round((cellWidth - gap) * 9 / 16) + Commons.Style.space(80) + gap
          cellHeight: Math.min(preferredCellHeight, Math.max(Commons.Style.space(160), Math.floor(height)))
          model: root.rows
          Controls.ScrollBar.vertical: Controls.ScrollBar {}

          WheelHandler {
            acceptedDevices: PointerDevice.Mouse
            target: null
            onWheel: function(event) {
              if (!event.angleDelta.y) return
              const maxY = Math.max(gallery.originY, gallery.contentHeight - gallery.height + gallery.originY)
              const step = gallery.cellHeight * 0.8 * Number(root.mouseScroll) * event.angleDelta.y / 120
              gallery.contentY = Math.max(gallery.originY, Math.min(maxY, gallery.contentY - step))
              event.accepted = true
            }
          }

          WheelHandler {
            acceptedDevices: PointerDevice.TouchPad
            target: null
            onWheel: function(event) {
              const delta = event.pixelDelta.y || event.angleDelta.y
              if (!delta) return
              const maxY = Math.max(gallery.originY, gallery.contentHeight - gallery.height + gallery.originY)
              const distance = event.pixelDelta.y ? delta * 2 : gallery.cellHeight * 0.8 * delta / 120
              gallery.contentY = Math.max(gallery.originY, Math.min(maxY, gallery.contentY - distance * Number(root.touchpadScroll)))
              event.accepted = true
            }
          }

          delegate: Rectangle {
            id: card
            TapHandler {
              acceptedButtons: Qt.RightButton
              enabled: card.local && !card.modelData.personal && /^[0-9]+$/.test(card.itemId)
              onTapped: removalMenu.popup()
            }
            Controls.Menu {
              id: removalMenu
              Controls.MenuItem {
                text: "🗑  " + root.translations.t("removeWorkshop")
                enabled: !root.removalBusy && !root.downloading && !root.applying && !root.videoBusy
                  && !root.queuedIds.includes(card.itemId)
                onTriggered: root.removalRequested(card.itemId, "")
              }
            }
            required property var modelData
            readonly property string itemId: modelData.workshopId
            readonly property bool local: !modelData.remote || !!modelData.downloaded
            readonly property bool playing: itemId === root.activeId
            readonly property bool busy: root.downloading && itemId === root.downloadId
            readonly property bool converting: root.applying && root.applyStage === "converting" && itemId === root.applyId
            readonly property bool hovered: cardHover.hovered

            width: gallery.cellWidth - gallery.gap
            height: gallery.cellHeight - gallery.gap
            z: hovered || playing ? 1 : 0
            scale: hovered ? 1.012 : 1.0
            color: Qt.tint(root.color, Commons.Util.alpha(Commons.Color.foreground,
              playing ? 0.10 : hovered ? 0.085 : 0.06))
            border.width: playing ? 2 : 1
            border.color: playing ? Commons.Color.accent
              : hovered ? Commons.Util.alpha(Commons.Color.foreground, 0.38)
              : Commons.Util.alpha(Commons.Color.foreground, 0.16)
            radius: Commons.Style.cornerRadius
            clip: true
            Behavior on color { ColorAnimation { duration: Commons.Style.duration(140) } }
            Behavior on border.color { ColorAnimation { duration: Commons.Style.duration(140) } }
            Behavior on scale {
              NumberAnimation {
                duration: Commons.Style.duration(160)
                easing.type: Easing.OutCubic
              }
            }
            HoverHandler { id: cardHover }

            ColumnLayout {
              anchors.fill: parent
              anchors.margins: Commons.Style.space(2)
              spacing: 0

              Item {
                Layout.fillWidth: true
                Layout.fillHeight: true

                Image {
                  id: preview
                  anchors.fill: parent
                  source: !card.modelData.remote && card.modelData.thumb ? Commons.Util.fileUrl(card.modelData.thumb) : ""
                  sourceSize.width: 480
                  sourceSize.height: 360
                  fillMode: Image.PreserveAspectCrop
                  asynchronous: true
                }

                Loader {
                  id: onlinePreview
                  readonly property RemoteThumbnail thumbnail: item as RemoteThumbnail
                  anchors.fill: parent
                  active: !!card.modelData.remote
                  sourceComponent: RemoteThumbnail {
                    address: card.modelData.thumb
                    animate: motion.animateImage
                    inView: !motion.paused
                  }
                }

                Label {
                  anchors.centerIn: parent
                  visible: preview.status !== Image.Ready && !motion.loaded && !onlinePreview.thumbnail?.ready
                  text: "󰋩"
                  color: Commons.Color.muted
                  font.pixelSize: root.typeScale.title
                }

                PreviewOverlay {
                  id: motion
                  anchors.fill: parent
                  mode: root.previewMode
                  remote: !!card.modelData.remote
                  paused: !root.visible || collectionsPanel.visible || viewer.visible || benchmark.visible || wallpaperSettings.visible || settings.visible || gallery.moving
                    || card.y + card.height <= gallery.contentY || card.y >= gallery.contentY + gallery.height
                  videoUrl: card.modelData.kind === "video" && card.modelData.file && !card.modelData.missing
                    ? Commons.Util.fileUrl(card.modelData.file) : ""
                  imageUrl: onlinePreview.thumbnail ? onlinePreview.thumbnail.fullSource : preview.source
                  onClicked: viewer.open(videoUrl.toString(), imageUrl.toString())
                }

                Rectangle {
                  visible: card.playing
                  readonly property bool moveDown: sceneActions.visible
                    && sceneActions.x < width + Commons.Style.space(16)
                  y: moveDown ? parent.height - height - Commons.Style.space(8) : Commons.Style.space(8)
                  anchors.left: parent.left
                  anchors.margins: Commons.Style.space(8)
                  z: 2
                  implicitWidth: activeBadge.implicitWidth + Commons.Style.space(16)
                  implicitHeight: activeBadge.implicitHeight + Commons.Style.space(8)
                  radius: height / 2
                  color: Commons.Util.alpha(Commons.Color.background, 0.84)
                  border.width: 1
                  border.color: Commons.Util.alpha(Commons.Color.accent, 0.70)

                  RowLayout {
                    id: activeBadge
                    anchors.centerIn: parent
                    spacing: Commons.Style.space(5)
                    Rectangle {
                      Layout.preferredWidth: Commons.Style.space(7)
                      Layout.preferredHeight: Commons.Style.space(7)
                      radius: width / 2
                      color: Commons.Color.accent
                    }
                    Label {
                      text: root.translations.t("playing")
                      color: Commons.Color.accent
                      font.bold: true
                      font.pixelSize: root.typeScale.bodySmall
                    }
                  }
                }

                RowLayout {
                  id: sceneActions
                  visible: !root.online && card.local && (card.modelData.kind === "scene" || !!card.modelData.recordingUrl)
                  anchors.top: parent.top
                  anchors.right: parent.right
                  anchors.margins: Commons.Style.space(8)
                  spacing: Commons.Style.space(6)
                  z: 2
                  OverlayButton {
                    text: root.translations.t(card.modelData.recordingUrl ? "trimVideo" : "optimize")
                    enabled: !root.videoBusy && !root.applying
                    onClicked: card.modelData.recordingUrl ? editor.open(card.modelData) : optimizer.open(card.modelData)
                  }
                }
              }

              ColumnLayout {
                Layout.fillWidth: true
                Layout.margins: Commons.Style.space(8)
                spacing: Commons.Style.space(6)

                RowLayout {
                  Layout.fillWidth: true
                  Label {
                    Layout.fillWidth: true
                    text: card.modelData.title
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    font.bold: true
                    color: card.playing ? Commons.Color.accent : root.palette.text
                  }
                  Button {
                    visible: card.local && ["scene", "video"].includes(card.modelData.kind)
                    enabled: !root.settingsBusy && !root.applying && !card.modelData.missing
                    text: card.modelData.renderSettings ? card.modelData.renderSettings.fps + " FPS" : "⚙"
                    foreground: card.modelData.renderSettings ? Commons.Color.accent : root.palette.text
                    tooltipText: root.translations.t("wallpaperSettings")
                    Accessible.name: tooltipText
                    onClicked: wallpaperSettings.open(card.modelData, root.renderFps, root.renderQuality)
                  }
                  Controls.ToolButton {
                    visible: card.local
                    text: "✎"
                    Accessible.name: root.translations.t("renameWallpaper")
                    Controls.ToolTip.text: Accessible.name
                    Controls.ToolTip.visible: hovered
                    Layout.preferredHeight: root.typeScale.body + 4
                    Layout.preferredWidth: Commons.Style.space(26)
                    padding: 0
                    background: Rectangle { color: "transparent" }
                    contentItem: Label {
                      text: "✎"
                      color: Commons.Color.accent
                      horizontalAlignment: Text.AlignHCenter
                      verticalAlignment: Text.AlignVCenter
                    }
                    onClicked: renameDialog.open(card.modelData)
                  }
                }

                RowLayout {
                  Layout.fillWidth: true
                  spacing: Commons.Style.space(5)

                  Button {
                    Layout.fillWidth: true
                    text: card.converting && root.applyProgress !== ""
                      ? "~" + root.applyProgress + "%"
                      : card.converting ? root.translations.t("converting")
                      : card.busy && root.downloadMessage === "downloading" && root.downloadProgress !== ""
                      ? "~" + root.downloadProgress + "%"
                      : root.translations.t(card.busy ? root.downloadMessage
                        : root.isUnsupported(card.modelData) ? "unsupportedShort"
                        : card.modelData.missing ? "videoMissing" : card.playing ? "reapply" : card.local ? "apply" : root.downloadLabel(card.itemId))
                    focusable: true
                    bordered: true
                    foreground: card.playing ? Commons.Color.accent : root.palette.text
                    enabled: !root.settingsBusy && !card.modelData.missing && !root.isUnsupported(card.modelData) && !root.applying
                      && (card.local || !root.queuedIds.includes(card.itemId))
                    onClicked: root.itemRequested(card.itemId, card.local)
                  }

                  Button {
                    visible: card.local
                    text: "+"
                    tooltipText: root.translations.t("manageMembership")
                    enabled: !root.videoBusy
                    onClicked: collectionsPanel.show(card.itemId)
                  }

                  Button {
                    visible: card.local
                    text: root.favorites.includes(card.itemId) ? "★" : "☆"
                    tooltipText: root.translations.t(root.favorites.includes(card.itemId) ? "removeFavorite" : "addFavorite")
                    foreground: root.favorites.includes(card.itemId) ? Commons.Color.accent : root.palette.text
                    focusable: true
                    enabled: !root.favoritesBusy
                    onClicked: root.favoriteRequested(card.itemId)
                  }

                  Button {
                    visible: card.converting
                    text: "×"
                    tooltipText: root.translations.t("cancelConversion")
                    focusable: true
                    onClicked: root.cancelRequested()
                  }

                  Button {
                    iconText: card.modelData.personal ? "×" : "󰏌"
                    tooltipText: root.translations.t(card.modelData.personal ? "removeVideo" : "openSteam")
                    focusable: true
                    enabled: !card.modelData.personal || (!card.playing && !root.videoBusy && !root.applying)
                    onClicked: {
                      if (card.modelData.personal) root.videoRequested("remove-video", card.itemId)
                      else root.openSteamRequested(card.itemId)
                    }
                  }
                }
              }
            }
          }
        }

        Label {
          anchors.centerIn: parent
          width: Math.min(parent.width, Commons.Style.space(460))
          visible: !root.rows.length
          horizontalAlignment: Text.AlignHCenter
          wrapMode: Text.Wrap
          color: root.statusWarning ? Commons.Color.warning : Commons.Color.muted
          text: root.group && !root.libraryRows.length && !root.libraryBusy && !root.statusWarning
            ? root.translations.t("collectionHint") : root.personalOnly && !root.libraryRows.length && !root.libraryBusy && !root.statusWarning
            ? root.translations.t("personalEmpty") : root.historyOnly && !root.libraryRows.length && !root.libraryBusy && !root.libraryFailed
            ? root.translations.t("historyEmpty") : root.favoritesOnly && !root.query && !root.rows.length && !root.libraryBusy
            ? root.translations.t("favoritesEmpty") : root.statusMessage ? root.statusText() : root.translations.t("noResults")
        }
      }

      RowLayout {
        Layout.fillWidth: true
        visible: root.jobs.length > 0
        Label {
          Layout.maximumWidth: Commons.Style.space(290)
          Layout.fillWidth: true
          text: root.jobs.length ? root.translations.t(root.queuePaused ? "queuePaused" : "queueCurrent").arg(root.jobs[0].title) : ""
          elide: Text.ElideRight
          font.bold: true
        }
        Controls.ComboBox {
          id: waiting
          visible: root.jobs.length > 1
          Layout.fillWidth: true
          Layout.preferredWidth: Commons.Style.space(240)
          model: root.jobs.slice(1)
          textRole: "title"
          displayText: root.translations.t("waitingCount").arg(Math.max(0, root.jobs.length - 1)) + " · " + currentText
        }
        Button {
          visible: root.jobs.length > 1
          text: root.translations.t("removeWaiting")
          enabled: waiting.currentIndex >= 0
          onClicked: {
            const job = root.jobs[waiting.currentIndex + 1]
            if (job) root.removeJobRequested(job.itemId)
          }
        }
        Button {
          visible: root.jobs.length > 1
          text: root.translations.t("clearWaiting")
          onClicked: root.clearWaitingRequested()
        }
        Button {
          visible: root.queuePaused
          text: root.translations.t("retryDownload")
          bordered: true
          onClicked: root.retryRequested()
        }
        Button {
          visible: root.queuePaused
          text: root.translations.t("skipDownload")
          onClicked: root.removeJobRequested(root.downloadId)
        }
      }

      DownloadStatus {
        Layout.fillWidth: true
        message: root.downloadMessage ? root.translations.t(root.downloadMessage) + (root.downloadMessage === "downloading" && root.downloadProgress !== "" ? " " + root.translations.t("progressEstimate").arg(root.downloadProgress) : "") : ""
        failed: root.downloadFailed
        actionVisible: root.downloadNeedsSignin || root.downloadMessage === "downloadError" || root.downloadMessage === "steamcmdMissing"
        actionLabel: root.translations.t(root.downloadNeedsSignin ? "steamSignin" : "openSteam")
        onActionTriggered: {
          if (root.downloadNeedsSignin) root.signinRequested()
          else root.openSteamRequested(root.downloadId)
        }
      }

      Label {
        Layout.fillWidth: true
        visible: root.missingDependencies !== ""
        text: root.translations.t("missingDependencies") + " " + root.missingDependencies
        color: Commons.Color.warning
        wrapMode: Text.Wrap
      }

      Label {
        Layout.fillWidth: true
        visible: root.online && root.catalogPartial && !root.catalogBusy
        text: root.translations.t("catalogPartial")
        color: Commons.Color.warning
        wrapMode: Text.Wrap
      }

      RowLayout {
        Layout.fillWidth: true
        visible: !!root.resources.count || !!root.resources.overlap
        spacing: Commons.Style.space(6)

        Button {
          enabled: !root.applying && !root.videoBusy
          text: root.translations.t("benchTitle")
          bordered: true
          onClicked: benchmark.open()
        }
        Item { Layout.fillWidth: true }

        Rectangle {
          visible: !!root.resources.overlap
          implicitWidth: overlapChip.implicitWidth + Commons.Style.space(16)
          implicitHeight: overlapChip.implicitHeight + Commons.Style.space(6)
          radius: height / 2
          color: Commons.Util.alpha(Commons.Color.warning, 0.12)
          border.width: 1
          border.color: Commons.Util.alpha(Commons.Color.warning, 0.45)
          RowLayout {
            id: overlapChip
            anchors.centerIn: parent
            spacing: Commons.Style.space(5)
            Label {
              text: "⚠"
              color: Commons.Color.warning
              font.pixelSize: root.typeScale.bodySmall
            }
            Label {
              text: root.translations.t("rendererOverlap")
              color: Commons.Color.warning
              font.pixelSize: root.typeScale.bodySmall
            }
          }
        }

        ResourceChip {
          visible: !!root.resources.count
          label: "VRAM"
          value: root.resources.fb == null ? "—" : Commons.I18n.formatNumber(root.resources.fb) + " MiB"
        }
        ResourceChip {
          visible: !!root.resources.count
          label: "GPU"
          value: root.resources.sm == null ? "—" : root.resources.sm + "%"
        }
        ResourceChip {
          visible: root.resources.dec !== undefined
          label: root.translations.t("decoderLabel")
          value: root.resources.dec + "%"
        }
        ResourceChip {
          visible: !!root.resources.count
          label: "CPU"
          value: root.resources.cpu == null ? "—" : root.resources.cpu + "%"
        }
        ResourceChip {
          visible: !!root.resources.count
          label: "RAM"
          value: root.resources.ram == null ? "—" : Commons.I18n.formatNumber(root.resources.ram) + " MiB"
        }
      }

      Repeater {
        model: root.resources.adapters || []
        delegate: Label {
          required property var modelData
          Layout.fillWidth: true
          color: Commons.Color.muted
          text: modelData.vendor + " · " + modelData.card + " · "
            + root.translations.t("deviceUsage") + " · GPU " + (modelData.gpu == null ? "—" : modelData.gpu + "%")
            + " · VRAM " + (modelData.vram == null ? "—" : modelData.vram + " MiB")
        }
      }

      RowLayout {
        Layout.fillWidth: true
        spacing: Commons.Style.space(8)

        Label {
          Layout.fillWidth: true
          text: root.statusMessage && root.rows.length ? root.statusText()
            : root.activeItem ? root.translations.t("activeWallpaper").arg(root.activeItem.title)
            : root.translations.t("inactiveWallpaper")
          color: root.statusWarning && root.rows.length ? Commons.Color.warning
            : root.activeItem && !root.statusMessage ? Commons.Color.accent : Commons.Color.muted
          elide: Text.ElideRight
        }

        Button {
          visible: root.online
          text: root.translations.t("previous")
          bordered: true
          focusable: true
          enabled: root.page > 1 && !root.catalogBusy
          onClicked: root.pageRequested(root.page - 1)
        }

        Label {
          visible: root.online
          text: Commons.I18n.formatNumber(root.page)
          color: Commons.Color.muted
        }

        Button {
          visible: root.online
          text: root.translations.t("next")
          bordered: true
          focusable: true
          enabled: root.page < 100 && root.catalogRows.length > 0 && !root.catalogBusy
          onClicked: root.pageRequested(root.page + 1)
        }
      }
    }
  }

  component CatalogTab: Button {
    id: tab
    property bool current: false
    focusable: true
    selected: current
    bordered: current
    foreground: current ? Commons.Color.accent : root.palette.text
    color: tab.current
      ? (tab.hot || tab.activeFocus
        ? Commons.Style.pressedFillFor(Commons.Color.accent, Commons.Color.accent, Commons.Color.urgent)
        : Commons.Style.selectedFillFor(Commons.Color.accent, Commons.Color.accent, Commons.Color.urgent))
      : (tab.hot || tab.activeFocus
        ? Commons.Style.hoverFillFor(root.palette.text, Commons.Color.accent, Commons.Color.urgent)
        : "transparent")
    Rectangle {
      anchors.horizontalCenter: parent.horizontalCenter
      anchors.bottom: parent.bottom
      anchors.bottomMargin: Commons.Style.space(2)
      width: Math.max(0, Math.min(parent.width - Commons.Style.space(16), Commons.Style.space(36)))
      height: Math.max(1, Commons.Style.space(2))
      radius: height / 2
      color: Commons.Color.accent
      visible: tab.current
    }
  }

  component OverlayButton: Rectangle {
    id: overlay
    property string text: ""
    property string tooltipText: ""
    readonly property bool hot: overlayHover.hovered && overlay.enabled
    signal clicked()
    implicitWidth: button.implicitWidth
    implicitHeight: button.implicitHeight
    radius: height / 2
    color: Commons.Util.alpha(Commons.Color.background, overlay.hot ? 0.94 : 0.80)
    border.width: 1
    border.color: overlay.hot ? Commons.Color.accent : Commons.Util.alpha(Commons.Color.foreground, 0.35)
    opacity: overlay.enabled ? 1 : 0.55
    Behavior on color { ColorAnimation { duration: Commons.Style.duration(120) } }
    Behavior on border.color { ColorAnimation { duration: Commons.Style.duration(120) } }
    HoverHandler { id: overlayHover }

    Button {
      id: button
      anchors.fill: parent
      text: overlay.text
      tooltipText: overlay.tooltipText
      enabled: overlay.enabled
      bordered: false
      foreground: Commons.Color.foreground
      onClicked: overlay.clicked()
    }
  }

  component ResourceChip: Rectangle {
    id: chip
    property string label: ""
    property string value: ""
    implicitWidth: chipRow.implicitWidth + Commons.Style.space(16)
    implicitHeight: chipRow.implicitHeight + Commons.Style.space(6)
    radius: height / 2
    color: Commons.Util.alpha(Commons.Color.foreground, 0.05)
    border.width: 1
    border.color: Commons.Util.alpha(Commons.Color.foreground, 0.12)

    RowLayout {
      id: chipRow
      anchors.centerIn: parent
      spacing: Commons.Style.space(4)
      Label {
        text: chip.label
        color: Commons.Color.muted
        font.pixelSize: root.typeScale.bodySmall
      }
      Label {
        text: chip.value
        color: root.palette.text
        font.bold: true
        font.pixelSize: root.typeScale.bodySmall
      }
    }
  }

  component Label: Text {
    textFormat: Text.PlainText
    color: root.palette.text
    font.family: root.typeScale.family
    font.pixelSize: root.typeScale.body
  }
}
