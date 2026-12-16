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
  title: "Steam Workshop Wallpaper"
  color: Commons.Color.background
  property var ownerScreen: null
  property var groups: []
  property bool groupsBusy: false
  property bool groupsFailed: false
  property string selection: ""
  readonly property var group: groups.find(entry => entry.name === selection)
  signal groupsRequested(var args)
  onGroupChanged: if (!group) selection = ""
  onSelectionChanged: resetScroll()
  property string previewVideo: ""
  property string previewImage: ""

  function openPreview(video, image) {
    previewVideo = video
    previewImage = image
    viewer.showFullScreen()
    viewer.requestActivate()
  }

  onVisibleChanged: {
    if (!visible) {
      viewer.hide()
      collectionsPanel.visible = false
    }
  }

  Window {
    id: viewer
    title: root.title
    color: "black"
    flags: Qt.Window | Qt.FramelessWindowHint
    visible: false

    Loader {
      anchors.fill: parent
      active: viewer.visible
      sourceComponent: PreviewMedia {
        videoUrl: root.previewVideo
        imageUrl: root.previewImage
      }
    }

    MouseArea {
      anchors.fill: parent
      cursorShape: Qt.PointingHandCursor
      onClicked: viewer.hide()
    }
    Shortcut { sequence: "Escape"; onActivated: viewer.hide() }
    Button {
      anchors.top: parent.top
      anchors.right: parent.right
      anchors.margins: Commons.Style.space(16)
      text: "×"
      bordered: true
      tooltipText: strings.t("close")
      onClicked: viewer.hide()
    }
  }
  implicitWidth: Math.min(Commons.Style.space(1100), ownerScreen ? ownerScreen.width - Commons.Style.space(36) : Infinity)
  implicitHeight: Math.min(Commons.Style.space(760), ownerScreen ? ownerScreen.height - Commons.Style.space(72) : Infinity)
  // Hyprland floats fixed-size windows without a user window rule.
  minimumSize: Qt.size(implicitWidth, implicitHeight)
  maximumSize: minimumSize

  property var sceneOptions: ({})
  property string renderFps: "30"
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
  property string cacheSize: "0 B"
  property int cacheFiles: 0
  property bool cacheActive: false
  property string cacheMessage: ""
  property string cacheFreed: ""
  property bool cacheBusy: false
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
  property string statusMessage: ""
  property bool statusWarning: false

  signal sceneOptionsRequested(var options)
  signal renderSettingsRequested(string fps, string quality)
  signal closeRequested()
  signal cancelRequested()
  signal clearCacheRequested()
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
    (linkId ? item.workshopId === linkId : item.title.toLowerCase().includes(query.toLowerCase())))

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
      ? strings.t("cacheCleared").arg(root.cacheFreed)
      : root.statusMessage ? strings.t(root.statusMessage) : ""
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
    title: strings.t("importVideo")
    nameFilters: ["Video (*.mp4 *.webm *.mkv *.MP4 *.WEBM *.MKV)"]
    onAccepted: {
      root.libraryInput = ""
      root.filtersRequested("all", root.ratingFilter)
      root.videoRequested("import-video", selectedFile.toString())
    }
  }

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("../../i18n") }

  Rectangle {
    anchors.fill: parent
    color: root.color

    Rectangle {
      id: settingsOverlay
      z: 100
      anchors.fill: parent
      visible: false
      color: "#bb000000"
      property var draft: ({})

      MouseArea { anchors.fill: parent }
      Rectangle {
        anchors.centerIn: parent
        width: Math.min(parent.width - Commons.Style.space(30), Commons.Style.space(650))
        height: settingsContent.implicitHeight + Commons.Style.space(36)
        color: root.color
        border.color: Qt.alpha(Commons.Color.foreground, 0.25)
        radius: Commons.Style.cornerRadius

        ColumnLayout {
          id: settingsContent
          anchors.left: parent.left
          anchors.right: parent.right
          anchors.top: parent.top
          anchors.margins: Commons.Style.space(18)
          spacing: Commons.Style.space(8)
          Label { text: strings.t("advancedSettings"); font.pixelSize: root.typeScale.title; font.bold: true }
          Label { text: strings.t("sceneOnly"); color: Commons.Color.muted; Layout.fillWidth: true; wrapMode: Text.Wrap }
          Repeater {
            model: [
              {key:"fullscreen", values:["pause", "continue"]},
              {key:"battery", values:["continue", "pause"]},
              {key:"post", values:["default", "disabled", "enabled", "ultra"]},
              {key:"shadows", values:["default", "disabled", "low", "medium", "high", "ultra"]},
              {key:"volumetrics", values:["default", "disabled", "low", "medium", "high", "ultra"]},
              {key:"msaa", values:["default", "none", "x2", "x4", "x8"]}
            ]
            delegate: RowLayout {
              id: optionRow
              required property var modelData
              Layout.fillWidth: true
              Label { text: strings.t("setting_" + optionRow.modelData.key); Layout.fillWidth: true }
              Dropdown {
                Layout.preferredWidth: Commons.Style.space(230)
                showLabel: false
                value: settingsOverlay.draft[optionRow.modelData.key] || "default"
                options: optionRow.modelData.values.map(v => ({value:v, label:strings.t("option_" + v)}))
                onChanged: function(v) {
                  const next = Object.assign({}, settingsOverlay.draft)
                  next[optionRow.modelData.key] = v
                  settingsOverlay.draft = next
                }
              }
            }
          }
          Label { text: strings.t("optionsApplyHint"); color: Commons.Color.muted; Layout.fillWidth: true; wrapMode: Text.Wrap }
          RowLayout {
            Layout.alignment: Qt.AlignRight
            Button { text: strings.t("cancel"); bordered: true; onClicked: settingsOverlay.visible = false }
            Button { text: strings.t("save"); bordered: true; onClicked: { root.sceneOptionsRequested(settingsOverlay.draft); settingsOverlay.visible = false } }
          }
        }
      }
    }

    CollectionsPanel {
      id: collectionsPanel
      anchors.fill: parent
      z: 110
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
        else if (settingsOverlay.visible) settingsOverlay.visible = false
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
        }

        Label {
          Layout.fillWidth: true
          text: root.group ? root.title + "  /  " + root.selection : root.title
          elide: Text.ElideRight
          font.pixelSize: root.typeScale.title
          font.bold: true
        }

        CatalogTab {
          current: !!root.group
          text: strings.t("collections")
          onClicked: collectionsPanel.show("")
        }

        Button {
          text: "×"
          tooltipText: strings.t("close")
          focusable: true
          onClicked: root.closeRequested()
        }
      }

      RowLayout {
        Layout.fillWidth: true
        spacing: Commons.Style.space(6)

        CatalogTab {
          text: strings.t("catalog")
          current: root.online
          onClicked: { root.selection = ""; root.tabRequested(true) }
        }

        CatalogTab {
          text: strings.t("downloadedCount").arg(Commons.I18n.formatNumber(root.downloaded.length))
          current: !root.online && !root.favoritesOnly && !root.historyOnly && !root.personalOnly && !root.group
          onClicked: { root.selection = ""; root.tabRequested(false) }
        }

        CatalogTab {
          text: strings.t("favorites")
          current: !root.online && root.favoritesOnly
          onClicked: { root.selection = ""; root.favoritesTabRequested() }
        }

        CatalogTab {
          text: strings.t("history")
          current: !root.online && root.historyOnly
          onClicked: { root.selection = ""; root.historyTabRequested() }
        }

        CatalogTab {
          text: strings.t("personal")
          current: root.personalOnly
          onClicked: { root.selection = ""; root.personalTabRequested() }
        }

        Controls.TextField {
          id: search
          Layout.fillWidth: true
          text: root.online ? root.catalogInput : root.libraryInput
          placeholderText: strings.t(root.online ? "catalogSearch" : "librarySearch")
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
          text: strings.t(!root.linkId ? "find" : root.isUnsupported(root.matchingItem)
            ? "unsupportedShort" : root.matchingItem ? "apply" : root.downloadLabel(root.linkId))
          bordered: true
          focusable: true
          enabled: root.linkId
            ? (!root.online || (root.ratingFilter === "all" && root.genreFilter === "all" && root.resolutionFilter === "all")) && !root.libraryBusy && !root.libraryFailed && !root.applying
              && !root.isUnsupported(root.matchingItem) && (!!root.matchingItem || !root.queuedIds.includes(root.linkId))
            : root.online && !root.catalogBusy
          onClicked: root.submitSearch()
        }

        Button {
          iconText: "󰑐"
          tooltipText: strings.t("refresh")
          bordered: true
          focusable: true
          enabled: !root.libraryBusy && (!root.online || !root.catalogBusy)
          onClicked: root.refreshRequested()
        }
      }

      RowLayout {
        Layout.fillWidth: true
        spacing: Commons.Style.space(5)

        Label { text: strings.t("filterType") }
        Repeater {
          model: ["all", "scene", "video"]
          delegate: CatalogTab {
            required property string modelData
            text: strings.t("filterType_" + modelData)
            current: root.typeFilter === modelData
            enabled: !root.online || !root.catalogBusy
            onClicked: root.filtersRequested(modelData, root.ratingFilter)
          }
        }
        Item { Layout.fillWidth: true }
        Button {
          visible: root.personalOnly
          text: strings.t(root.videoBusy ? "videoBusy" : "importVideo")
          enabled: !root.videoBusy && !root.applying
          bordered: true
          onClicked: videoPicker.open()
        }
        Label { visible: root.online; text: strings.t("filterRating") }
        Repeater {
          model: ["all", "everyone", "questionable", "mature"]
          delegate: CatalogTab {
            required property string modelData
            visible: root.online
            text: strings.t("filterRating_" + modelData)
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

        Label { text: strings.t("filterGenre") }
        Dropdown {
          Layout.preferredWidth: Commons.Style.space(180)
          showLabel: false
          enabled: !root.catalogBusy
          value: root.genreFilter
          options: ["all", "Anime", "Nature", "Cyberpunk", "Game", "Landscape", "Fantasy", "Abstract", "Animal", "Music", "Sci-Fi", "Relaxing", "Pixel art"].map(value =>
            ({ value: value, label: strings.t("genre_" + value) }))
          onChanged: function(value) { root.extraFiltersRequested(value, root.resolutionFilter) }
        }

        Label { text: strings.t("filterResolution") }
        Dropdown {
          Layout.preferredWidth: Commons.Style.space(180)
          showLabel: false
          enabled: !root.catalogBusy
          value: root.resolutionFilter
          options: ["all", "1280 x 720", "1920 x 1080", "2560 x 1440", "3840 x 2160", "2560 x 1080", "3440 x 1440", "1080 x 1920", "Dynamic resolution"].map(value =>
            ({ value: value, label: value === "all" ? strings.t("filterType_all")
              : value === "Dynamic resolution" ? strings.t("dynamicResolution") : value }))
          onChanged: function(value) { root.extraFiltersRequested(root.genreFilter, value) }
        }
        Label { text: strings.t("sortLabel") }
        Dropdown {
          Layout.preferredWidth: Commons.Style.space(175)
          showLabel: false
          enabled: !root.catalogBusy
          value: root.catalogSort
          options: ["day", "week", "month", "year", "recent"].map(v => ({ value: v, label: strings.t("sort_" + v) }))
          onChanged: function(v) { root.sortRequested(v) }
        }
        Item { Layout.fillWidth: true }
      }

      RowLayout {
        Layout.fillWidth: true
        spacing: Commons.Style.space(8)
        Button {
          text: strings.t("advancedSettings")
          bordered: true
          onClicked: {
            settingsOverlay.draft = Object.assign({}, root.sceneOptions)
            settingsOverlay.visible = true
          }
        }
        Label { text: strings.t("sceneSettings") }
        Label { text: "FPS:" }
        Dropdown {
          Layout.preferredWidth: Commons.Style.space(85)
          showLabel: false
          value: root.renderFps
          options: ["15", "30", "60", "120"].map(v => ({ value: v, label: v }))
          onChanged: function(v) { root.renderSettingsRequested(v, root.renderQuality) }
        }
        Label { text: strings.t("quality") }
        Dropdown {
          Layout.preferredWidth: Commons.Style.space(150)
          showLabel: false
          value: root.renderQuality
          options: ["full", "half", "quarter"].map(v => ({ value: v, label: strings.t("quality_" + v) }))
          onChanged: function(v) { root.renderSettingsRequested(root.renderFps, v) }
        }
        Label { text: strings.t("settingsApplyHint"); color: Commons.Color.muted; Layout.fillWidth: true }
      }

      RowLayout {
        Layout.fillWidth: true
        spacing: Commons.Style.space(8)

        Label {
          text: strings.t("videoCache") + " " + root.cacheSize + " · " + strings.t("cacheFiles").arg(root.cacheFiles)
          color: Commons.Color.muted
        }

        Button {
          text: strings.t("clearCache")
          focusable: true
          enabled: root.cacheFiles > 0 && !root.applying && !root.downloading && !root.cacheBusy
          onClicked: root.clearCacheRequested()
        }

        Label {
          Layout.fillWidth: true
          text: strings.t(root.cacheActive ? "cacheActiveHint" : "cacheIdleHint")
          color: Commons.Color.muted
          elide: Text.ElideRight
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
          cellHeight: Math.round((cellWidth - gap) * 9 / 16) + Commons.Style.space(48) + gap
          model: root.rows
          Controls.ScrollBar.vertical: Controls.ScrollBar {}

          WheelHandler {
            acceptedDevices: PointerDevice.Mouse
            target: null
            onWheel: function(event) {
              if (!event.angleDelta.y) return
              const maxY = Math.max(gallery.originY, gallery.contentHeight - gallery.height + gallery.originY)
              const step = gallery.cellHeight * 0.8 * event.angleDelta.y / 120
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
              gallery.contentY = Math.max(gallery.originY, Math.min(maxY, gallery.contentY - distance))
              event.accepted = true
            }
          }

          delegate: Rectangle {
            id: card
            required property var modelData
            readonly property string itemId: modelData.workshopId
            readonly property bool local: !modelData.remote || modelData.downloaded
            readonly property bool playing: itemId === root.activeId
            readonly property bool busy: root.downloading && itemId === root.downloadId
            readonly property bool converting: root.applying && root.applyStage === "converting" && itemId === root.applyId

            width: gallery.cellWidth - gallery.gap
            height: gallery.cellHeight - gallery.gap
            color: Qt.tint(root.color, Qt.alpha(Commons.Color.foreground, 0.06))
            border.color: playing ? Commons.Color.accent : Qt.alpha(Commons.Color.foreground, 0.16)
            radius: Commons.Style.cornerRadius
            clip: true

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
                  property bool fallbackTried: false
                  readonly property string originalSource: !card.modelData.thumb ? "" : card.modelData.remote
                    ? card.modelData.thumb : Commons.Util.fileUrl(card.modelData.thumb)
                  source: fallbackTried ? originalSource.replace("https://images.steamusercontent.com/", "https://steamuserimages-a.akamaihd.net/") : originalSource
                  onOriginalSourceChanged: fallbackTried = false
                  onStatusChanged: {
                    if (status === Image.Error && !fallbackTried && originalSource.startsWith("https://images.steamusercontent.com/"))
                      fallbackTried = true
                  }
                  sourceSize.width: 480
                  sourceSize.height: 360
                  fillMode: Image.PreserveAspectCrop
                  asynchronous: true
                }

                Label {
                  anchors.centerIn: parent
                  visible: preview.status !== Image.Ready && !motion.loaded
                  text: "󰋩"
                  color: Commons.Color.muted
                  font.pixelSize: root.typeScale.title
                }

                PreviewOverlay {
                  id: motion
                  anchors.fill: parent
                  paused: !root.visible || collectionsPanel.visible || viewer.visible || settingsOverlay.visible || gallery.moving
                  videoUrl: card.modelData.kind === "video" && card.modelData.file && !card.modelData.missing
                    ? Commons.Util.fileUrl(card.modelData.file) : ""
                  imageUrl: preview.source
                  onClicked: root.openPreview(videoUrl.toString(), card.modelData.remote
                    ? imageUrl.toString().replace("imw=480", "imw=1920") : imageUrl.toString())
                }
              }

              RowLayout {
                Layout.fillWidth: true
                Layout.margins: Commons.Style.space(6)
                spacing: Commons.Style.space(6)

                Label {
                  Layout.fillWidth: true
                  text: card.modelData.title
                  textFormat: Text.PlainText
                  elide: Text.ElideRight
                  font.bold: true
                }

                Button {
                  visible: card.local
                  text: "+"
                  tooltipText: strings.t("manageMembership")
                  enabled: !root.videoBusy
                  onClicked: collectionsPanel.show(card.itemId)
                }

                Button {
                  visible: card.local
                  text: root.favorites.includes(card.itemId) ? "★" : "☆"
                  tooltipText: strings.t(root.favorites.includes(card.itemId) ? "removeFavorite" : "addFavorite")
                  foreground: root.favorites.includes(card.itemId) ? Commons.Color.accent : root.palette.text
                  focusable: true
                  enabled: !root.favoritesBusy
                  onClicked: root.favoriteRequested(card.itemId)
                }

                Button {
                  text: card.converting && root.applyProgress !== ""
                    ? "~" + root.applyProgress + "%"
                    : card.converting ? strings.t("converting")
                    : card.busy && root.downloadMessage === "downloading" && root.downloadProgress !== ""
                    ? "~" + root.downloadProgress + "%"
                    : strings.t(card.busy ? root.downloadMessage
                      : root.isUnsupported(card.modelData) ? "unsupportedShort"
                      : card.modelData.missing ? "videoMissing" : card.playing ? "playing" : card.local ? "apply" : root.downloadLabel(card.itemId))
                  focusable: true
                  bordered: true
                  enabled: !card.playing && !card.modelData.missing && !root.isUnsupported(card.modelData) && !root.applying
                    && (card.local || !root.queuedIds.includes(card.itemId))
                  onClicked: root.itemRequested(card.itemId, card.local)
                }

                Button {
                  visible: card.converting
                  text: "×"
                  tooltipText: strings.t("cancelConversion")
                  focusable: true
                  onClicked: root.cancelRequested()
                }

                Button {
                  iconText: card.modelData.personal ? "×" : "󰏌"
                  tooltipText: strings.t(card.modelData.personal ? "removeVideo" : "openSteam")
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

        Label {
          anchors.centerIn: parent
          width: Math.min(parent.width, Commons.Style.space(460))
          visible: !root.rows.length
          horizontalAlignment: Text.AlignHCenter
          wrapMode: Text.Wrap
          color: root.statusWarning ? Commons.Color.warning : Commons.Color.muted
          text: root.group && !root.libraryRows.length && !root.libraryBusy && !root.statusWarning
            ? strings.t("collectionHint") : root.personalOnly && !root.libraryRows.length && !root.libraryBusy && !root.statusWarning
            ? strings.t("personalEmpty") : root.historyOnly && !root.libraryRows.length && !root.libraryBusy && !root.libraryFailed
            ? strings.t("historyEmpty") : root.favoritesOnly && !root.query && !root.rows.length && !root.libraryBusy
            ? strings.t("favoritesEmpty") : root.statusMessage ? root.statusText() : strings.t("noResults")
        }
      }

      RowLayout {
        Layout.fillWidth: true
        visible: root.jobs.length > 0
        Label {
          Layout.maximumWidth: Commons.Style.space(290)
          Layout.fillWidth: true
          text: root.jobs.length ? strings.t(root.queuePaused ? "queuePaused" : "queueCurrent").arg(root.jobs[0].title) : ""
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
          displayText: strings.t("waitingCount").arg(Math.max(0, root.jobs.length - 1)) + " · " + currentText
        }
        Button {
          visible: root.jobs.length > 1
          text: strings.t("removeWaiting")
          enabled: waiting.currentIndex >= 0
          onClicked: {
            const job = root.jobs[waiting.currentIndex + 1]
            if (job) root.removeJobRequested(job.itemId)
          }
        }
        Button {
          visible: root.jobs.length > 1
          text: strings.t("clearWaiting")
          onClicked: root.clearWaitingRequested()
        }
        Button {
          visible: root.queuePaused
          text: strings.t("retryDownload")
          bordered: true
          onClicked: root.retryRequested()
        }
        Button {
          visible: root.queuePaused
          text: strings.t("skipDownload")
          onClicked: root.removeJobRequested(root.downloadId)
        }
      }

      DownloadStatus {
        Layout.fillWidth: true
        message: root.downloadMessage ? strings.t(root.downloadMessage) + (root.downloadMessage === "downloading" && root.downloadProgress !== "" ? " " + strings.t("progressEstimate").arg(root.downloadProgress) : "") : ""
        failed: root.downloadFailed
        actionVisible: root.downloadNeedsSignin || root.downloadMessage === "downloadError" || root.downloadMessage === "steamcmdMissing"
        actionLabel: strings.t(root.downloadNeedsSignin ? "steamSignin" : "openSteam")
        onActionTriggered: {
          if (root.downloadNeedsSignin) root.signinRequested()
          else root.openSteamRequested(root.downloadId)
        }
      }

      Label {
        Layout.fillWidth: true
        visible: root.missingDependencies !== ""
        text: strings.t("missingDependencies") + " " + root.missingDependencies
        color: Commons.Color.warning
        wrapMode: Text.Wrap
      }

      Label {
        Layout.fillWidth: true
        visible: root.online && root.catalogPartial && !root.catalogBusy
        text: strings.t("catalogPartial")
        color: Commons.Color.warning
        wrapMode: Text.Wrap
      }

      RowLayout {
        Layout.fillWidth: true
        spacing: Commons.Style.space(6)

        Label {
          Layout.fillWidth: true
          text: root.statusMessage && root.rows.length ? root.statusText()
            : root.activeItem ? strings.t("activeWallpaper").arg(root.activeItem.title)
            : strings.t("inactiveWallpaper")
          color: root.statusWarning && root.rows.length ? Commons.Color.warning : Commons.Color.muted
          elide: Text.ElideRight
        }

        Button {
          visible: root.online
          text: strings.t("previous")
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
          text: strings.t("next")
          focusable: true
          enabled: root.page < 100 && root.catalogRows.length > 0 && !root.catalogBusy
          onClicked: root.pageRequested(root.page + 1)
        }
      }
    }
  }

  component CatalogTab: Button {
    property bool current: false
    focusable: true
    foreground: current ? Commons.Color.accent : root.palette.text
    background: current ? Qt.tint(root.color, Qt.alpha(Commons.Color.accent, 0.18)) : "transparent"
  }

  component Label: Text {
    textFormat: Text.PlainText
    color: root.palette.text
    font.family: root.typeScale.family
    font.pixelSize: root.typeScale.body
  }
}
