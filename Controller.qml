import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import "ui/components" as Components

Item {
  id: root
  property var ownerScreen
  property bool standalone: false
  readonly property bool omarchy: !standalone || Quickshell.env("LWM_DESKTOP") === "omarchy"
  readonly property string tooltip: widgetStrings.t(applyMessage || "tooltip")
  readonly property string backgroundDir: !omarchy ? "" : Quickshell.env("HOME") + "/.local/state/omarchy/current"
  readonly property string python: Quickshell.env("LWM_PYTHON") || "python"
  readonly property string script: decodeURIComponent(String(Qt.resolvedUrl("plugin.py")).replace(/^file:\/\//, ""))
  property var sceneOptions: ({fullscreen:"pause", battery:"continue", post:"default", shadows:"default", volumetrics:"default", msaa:"default"})
  property var profileSnapshot: null
  property var profileBefore: null
  property bool renderConfigured: false
  property string renderFps: "30"
  property string previewMode: "always"
  property string mouseScroll: "1"
  property string touchpadScroll: "1"
  property string renderQuality: "full"
  property bool catalogOpen: false
  property var diagnostics: ({})
  property string missingDependencies: ""
  property bool monitorLayoutActive: false
  property string activeId: ""
  property bool recoveryPending: false
  property string applyMessage: ""
  property string applyId: ""
  property string applyStage: ""
  property string applyProgress: ""
  property bool listFailed: false
  property bool listRefreshPending: false
  property bool listRefreshInFlight: false
  property string listError: "libraryError"
  property var wallpapers: []
  property var automaticFailures: ({})
  property var themeBinding: ({})
  property var schedule: ({})
  property var playlist: ({})
  property var groups: []
  property bool groupsFailed: false
  property var favorites: []
  property bool favoritesOnly: false
  property bool personalOnly: false
  property bool historyOnly: false
  property var historyIds: []
  property bool online: true
  property var results: []
  property int page: 1
  property string searchTerm: ""
  property string typeFilter: "all"
  property string ratingFilter: "all"
  property string genreFilter: "all"
  property string resolutionFilter: "all"
  property string catalogSort: "week"
  property bool catalogFailed: false
  property bool catalogPartial: false
  property bool openedStore: false
  property string downloadId: ""
  property string downloadProgress: ""
  property string downloadMessage: ""
  property bool downloadFailed: false
  property bool downloadNeedsSignin: false
  property string steamSessionStamp: ""
  readonly property var catalogRows: results.map(item => {
    const local = wallpapers.find(entry => entry.workshopId === item.workshopId)
    return { workshopId: item.workshopId, title: local ? local.title : item.title, originalTitle: local ? local.originalTitle : "", thumb: item.thumb,
      renderSettings: local?.renderSettings, remote: true, downloaded: !!local, file: local ? local.file : "", kind: local ? local.kind : "" }
  })

  readonly property string stateDir: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state")
    + (omarchy ? "/omarchy/kaba4ok.live-wallpaper/" : "/linux-live-wallpaper/")

  // Read authoritative CLI results after atomic replacements by another controller.
  component SharedState: FileView {
    id: shared
    required property string filename
    required property var refresh
    path: root.stateDir + filename
    watchChanges: true
    printErrors: false
    onFileChanged: {
      reload()
      debounce.restart()
    }
    property Timer debounce: Timer {
      interval: 180
      onTriggered: if (!shared.refresh()) restart()
    }
  }

  function reread(proc, action) {
    if (proc.running) return false
    proc.command = [root.python, root.script, action]
    proc.running = true
    return true
  }

  SharedState {
    filename: "playlist.json"
    refresh: () => root.reread(playlistProc, "playlist")
  }
  SharedState {
    filename: "schedule.json"
    refresh: () => root.reread(scheduleProc, "schedule")
  }
  SharedState {
    filename: "playback.json"
    refresh: () => {
      if (applyProc.running || statusProc.running || catalog.benchmarkSwitching) return false
      statusProc.running = true
      return true
    }
  }
  SharedState {
    filename: "download-queue.json"
    refresh: () => {
      if (!downloadQueue.running) queueStorage.request([])
      return true
    }
  }

  function close() {
    catalogOpen = false
    if (!setup.initial) setup.hide()
  }

  function checkTools() {
    if (diagnosticProc.running) return
    diagnostics = ({})
    diagnosticProc.running = true
  }

  function openCatalog() {
    catalogOpen = true
    updateGroups([])
    if (!favoritesProc.running) {
      favoritesProc.command = [root.python, root.script, "favorites"]
      favoritesProc.running = true
    }
    settingsReadProc.running = true
    dependenciesProc.running = true
    refreshLibrary()
    videoStorage.refreshCache()
    steamSessionProc.running = true
    statusProc.running = true
    if (online && !results.length) browse(searchTerm, page)
  }

  function updateGroups(args) {
    if (groupsProc.running) return
    groupsFailed = false
    groupsProc.command = [root.python, script, "collections"].concat(args)
    groupsProc.running = true
  }

  function refreshLibrary() {
    if (listRefreshInFlight || listProc.running) listRefreshPending = true
    else {
      listRefreshInFlight = true
      listProc.running = true
    }
  }

  Process {
    id: themeBindingProc
    running: root.omarchy
    command: [root.python, root.script, "theme-bindings"]
    stdout: StdioCollector {
      onStreamFinished: {
        try { root.themeBinding = JSON.parse(text) }
        catch (_) { root.applyMessage = "configError" }
      }
    }
    onExited: code => { if (code !== 0) root.applyMessage = "configError" }
  }
  Timer {
    interval: 5000
    running: root.omarchy
    repeat: true
    onTriggered: {
      if (themeBindingProc.running || applyProc.running || fullscreenProc.running || catalog.benchmarkSwitching || videoProc.running) return
      if (root.themeBinding.pending) root.run("theme-tick", "")
      else {
        themeBindingProc.command = [root.python, root.script, "theme-bindings"]
        themeBindingProc.running = true
      }
    }
  }
  Process {
    id: scheduleProc
    running: true
    command: [root.python, root.script, "schedule"]
    stdout: StdioCollector {
      onStreamFinished: {
        try { root.schedule = JSON.parse(text) }
        catch (_) { root.applyMessage = "configError" }
      }
    }
    onExited: code => { if (code !== 0) root.applyMessage = "configError" }
  }
  Timer {
    interval: 15000
    running: !!root.schedule.enabled
    repeat: true
    triggeredOnStart: true
    onTriggered: {
      if (root.scheduleDue() && !root.monitorLayoutActive && !root.themeBinding.pending && !applyProc.running && !fullscreenProc.running && !catalog.benchmarkSwitching && !videoProc.running && !scheduleProc.running)
        root.run("schedule-tick", "")
    }
  }
  function scheduleDue() {
    const times = Object.keys(schedule.entries || {}).sort()
    if (!times.length) return false
    const now = new Date()
    const eligible = times.filter(time => time <= Qt.formatDateTime(now, "HH:mm"))
    const time = eligible.length ? eligible[eligible.length - 1] : times[times.length - 1]
    if (!eligible.length) now.setDate(now.getDate() - 1)
    return Qt.formatDate(now, "yyyy-MM-dd") + "T" + time !== schedule.last
  }

  Process {
    id: playlistProc
    running: true
    command: [root.python, root.script, "playlist"]
    stdout: StdioCollector {
      onStreamFinished: {
        try { root.playlist = JSON.parse(text); if (root.playlist.name && !root.schedule.enabled) playlistTimer.restart() }
        catch (_) { root.applyMessage = "configError" }
      }
    }
    onExited: code => { if (code !== 0) root.applyMessage = "configError" }
  }

  Timer {
    id: playlistTimer
    interval: root.playlist.start ? 15000 : Math.max(1, root.playlist.minutes || 1) * 60000
    running: !!root.playlist.name && !root.schedule.enabled
    repeat: true
    onTriggered: {
      if (!root.monitorLayoutActive && !root.themeBinding.pending && !applyProc.running && !fullscreenProc.running && !catalog.benchmarkSwitching && !videoProc.running)
        root.run("playlist-tick", "")
    }
  }

  function run(action, id) {
    if (applyProc.running) return
    if ((automaticFailures[action]?.retryAt || 0) > Date.now()) return
    if (action !== "playlist-tick" && playlistTimer.running) playlistTimer.restart()
    applyMessage = ""
    applyStage = ""
    applyProgress = ""
    applyId = id || ""
    applyProc.command = [root.python, script, action]
    if (id) applyProc.command = [root.python, script, action, id]
    applyProc.running = true
  }

  function cancelApply() {
    if (!applyProc.running || applyStage !== "converting") return
    applyProc.running = false
    applyStage = ""
    applyProgress = ""
    applyMessage = "cancelled"
  }

  function browse(query, targetPage) {
    if (catalogProc.running) return
    searchTerm = query.trim()
    page = targetPage
    results = []
    openedStore = false
    catalogFailed = false
    catalogPartial = false
    catalogProc.command = [root.python, script, "catalog", searchTerm, String(page), typeFilter, ratingFilter, genreFilter, resolutionFilter, catalogSort]
    catalogProc.running = true
  }

  function showCatalog(value) {
    if (online === value) return
    online = value
    openedStore = false
    if (online && !results.length) browse(searchTerm, page)
    if (!online) refreshLibrary()
  }

  Components.VideoStorage {
    id: videoStorage
    script: root.script
  }

  Components.QueueStorage {
    id: queueStorage
    script: root.script
    onLoaded: data => {
      if ((root.downloadMessage === "queueWaiting" || downloadQueue.paused) && data.jobs[0]?.itemId !== root.downloadId) {
        root.downloadFailed = false
        root.downloadNeedsSignin = false
        root.downloadMessage = ""
        root.downloadId = ""
        root.refreshLibrary()
      }
      downloadQueue.restore(data)
    }
    onFailed: {
      root.downloadFailed = true
      root.downloadMessage = "queueError"
    }
  }

  Components.DownloadQueue {
    id: downloadQueue
    storage: queueStorage
    onPauseRestored: (itemId, code) => {
      root.downloadId = itemId
      root.showDownloadResult(code)
    }
    onStartRequested: itemId => root.startDownload(itemId)
  }

  function showDownloadResult(code) {
    const messages = ["downloadedOk", "downloadError", "unsupported", "signinNeeded", "noLicense", "steamcmdMissing", "downloadError", "downloadError", "queueWaiting", "configError"]
    downloadProgress = ""
    downloadFailed = code !== 0 && code !== 8
    downloadNeedsSignin = code === 3 || code === 4
    downloadMessage = messages[code] || "downloadError"
  }

  function startDownload(id) {
    openedStore = false
    downloadFailed = false
    downloadNeedsSignin = false
    downloadId = id
    downloadProgress = ""
    downloadMessage = "checkingLicense"
    downloadProc.command = [root.python, script, "download-queued", id]
    downloadProc.running = true
  }

  function signIntoSteam() {
    Quickshell.execDetached((omarchy ? ["omarchy", "launch", "terminal", "-e"] : [Quickshell.env("TERMINAL") || "xterm", "-e"]).concat([root.python, script, "steam-signin"]))
    close()
  }

  function openSteam(id) {
    if (!/^[0-9]{1,20}$/.test(id)) return
    Quickshell.execDetached(["steam", "steam://url/CommunityFilePage/" + id])
    openedStore = true
    close()
  }

  Components.PluginStrings { id: widgetStrings }

  function start() { setup.start() }

  Components.SetupWindow {
    id: setup
    standalone: root.standalone
    script: root.script
    strings: widgetStrings
    diagnostics: root.diagnostics
    checkingTools: diagnosticProc.running
    transientParent: root.catalogOpen ? catalog.contentItem.Window.window : null
    onCheckTools: root.checkTools()
    onChosen: function(tab) {
      if (tab) {
        catalog.selection = ""
        root.personalOnly = tab === "personal"
        root.favoritesOnly = false
        root.historyOnly = false
        root.online = tab === "catalog"
      }
      root.openCatalog()
    }
  }

  Components.CatalogWindow {
    id: catalog
    removalBusy: removalProc.running
    onRemovalRequested: (key, token) => {
      if (removalProc.running) return
      removalProc.command = [root.python, root.script, "remove-workshop", key].concat(token ? [token] : [])
      removalProc.running = true
    }
    title: root.standalone ? "Linux Live Wallpaper Manager" : "Steam Workshop Wallpaper"
    standalone: root.standalone
    onToggleRequested: root.run("toggle", "")
    onBenchmarkFinished: { statusProc.running = true; root.scheduleFullscreen(); videoStorage.refreshCache() }
    translations: widgetStrings
    pluginScript: root.script
    onLibraryMetadataChanged: root.refreshLibrary()
    onTrimRequested: (key, start, end, fade) => {
      if (videoProc.running) return
      catalog.optimizedId = ""
      catalog.optimizationMessage = "trimming"
      videoProc.command = [root.python, root.script, "trim-video", key, String(start), String(end), String(fade)]
      videoProc.running = true
    }
    onLanguageRequested: function(language) {
      languageProc.command = [root.python, root.script, "language", language]
      languageProc.running = true
    }
    monitorLayoutActive: root.monitorLayoutActive
    onMonitorLayoutRequested: layout => root.run("monitor-layout-apply", JSON.stringify(layout))
    themeBinding: root.themeBinding
    themeBindingBusy: themeBindingProc.running
    onThemeBindingRequested: args => {
      if (themeBindingProc.running) return
      themeBindingProc.command = [root.python, root.script, "theme-bindings"].concat(args)
      themeBindingProc.running = true
    }
    schedule: root.schedule
    onScheduleRequested: args => {
      if (scheduleProc.running) return
      scheduleProc.command = [root.python, root.script, "schedule"].concat(args)
      scheduleProc.running = true
    }
    playlist: root.playlist
    onPlaylistRequested: args => {
      if (playlistProc.running) return
      playlistProc.command = [root.python, root.script, "playlist"].concat(args)
      playlistProc.running = true
    }
    groups: root.groups
    groupsBusy: groupsProc.running
    groupsFailed: root.groupsFailed
    onGroupsRequested: args => root.updateGroups(args)
    previewMode: root.previewMode
    mouseScroll: root.mouseScroll
    touchpadScroll: root.touchpadScroll
    onScrollSettingsRequested: (mouse, touchpad) => {
      scrollProc.command = [root.python, root.script, "scroll-speed", mouse, touchpad]
      scrollProc.running = true
    }
    onPreviewModeRequested: function(mode) {
      previewProc.command = [root.python, root.script, "preview-mode", mode]
      previewProc.running = true
    }
    onScaleRequested: percent => {
      scaleProc.command = [root.python, root.script, "ui-scale", percent]
      scaleProc.running = true
    }
    settingsBusy: scaleProc.running || scrollProc.running || languageProc.running || previewProc.running || !root.profileSnapshot || settingsReadProc.running || settingsSaveProc.running
    sceneOptions: root.sceneOptions
    profileBefore: root.profileBefore
    renderConfigured: root.renderConfigured
    renderFps: root.renderFps
    renderQuality: root.renderQuality
    visible: root.catalogOpen
    ownerScreen: root.ownerScreen
    online: root.online
    typeFilter: root.typeFilter
    ratingFilter: root.ratingFilter
    genreFilter: root.genreFilter
    resolutionFilter: root.resolutionFilter
    catalogSort: root.catalogSort
    favorites: root.favorites
    favoritesOnly: root.favoritesOnly
    personalOnly: root.personalOnly
    videoBusy: videoProc.running
    historyOnly: root.historyOnly
    historyIds: root.historyIds
    favoritesBusy: favoritesProc.running
    wallpapers: root.wallpapers
    catalogRows: root.catalogRows
    page: root.page
    activeId: root.activeId
    applying: applyProc.running
    applyId: root.applyId
    applyStage: root.applyStage
    applyProgress: root.applyProgress
    storage: videoStorage
    downloading: downloadQueue.running
    jobs: downloadQueue.jobs
    queuePaused: downloadQueue.paused
    onRetryRequested: downloadQueue.retry()
    onClearWaitingRequested: downloadQueue.clearWaiting()
    onRemoveJobRequested: function(itemId) {
      if (itemId === root.downloadId && downloadQueue.paused) {
        root.downloadMessage = ""
        root.downloadNeedsSignin = false
        root.downloadFailed = false
        root.downloadId = ""
      }
      downloadQueue.remove(itemId)
    }
    downloadId: root.downloadId
    downloadProgress: root.downloadProgress
    downloadMessage: root.downloadMessage
    downloadFailed: root.downloadFailed
    downloadNeedsSignin: root.downloadNeedsSignin
    libraryBusy: listProc.running
    libraryFailed: root.listFailed
    catalogBusy: catalogProc.running
    catalogPartial: root.catalogPartial
    diagnostics: root.diagnostics
    checkingTools: diagnosticProc.running
    onCheckTools: root.checkTools()
    onSetupRequested: setup.open(false)
    missingDependencies: root.missingDependencies
    statusMessage: root.applyMessage || videoStorage.cacheMessage || (applyProc.running
      ? (root.applyStage === "converting" ? "converting" : "switching")
      : root.openedStore ? "subscribe" : root.online
      ? (catalogProc.running ? "catalogLoading" : root.catalogFailed ? "catalogError" : !root.results.length ? "noResults" : "")
      : (listProc.running ? "loading" : root.listFailed ? root.listError : !root.wallpapers.length ? "empty" : ""))
    statusWarning: root.applyMessage !== "" ||
      videoStorage.cacheWarning ||
      (root.online ? root.catalogFailed : root.listFailed)

    onVisibleChanged: {
      if (!visible) root.close()
    }
    onPlaybackRequested: data => {
      settingsSaveProc.command = [root.python, root.script, "save-playback", JSON.stringify(Object.assign({}, data, {expected: root.profileSnapshot}))]
      settingsSaveProc.running = true
    }
    onCloseRequested: root.close()
    onCancelRequested: root.cancelApply()
    onPersonalTabRequested: {
      root.personalOnly = true
      root.historyOnly = false
      root.favoritesOnly = false
      root.showCatalog(false)
    }
    onCancelCapture: if (videoProc.running && videoProc.command[2] === "record-scene") videoProc.signal(15)
    onVideoRequested: function(action, value) {
      if (videoProc.running) return
      root.applyMessage = ""
      if (action === "optimize" || action === "record-scene") {
        catalog.optimizedId = ""
        catalog.optimizationMessage = action === "record-scene" ? "recordingScene" : "optimizing"
      }
      catalog.captureProgress = 0
      videoProc.command = [root.python, root.script, action, value].concat(action === "record-scene" ? catalog.captureArgs : [])
      videoProc.running = true
    }
    onTabRequested: function(online) {
      root.personalOnly = false
      root.historyOnly = false
      root.favoritesOnly = false
      root.showCatalog(online)
    }
    onHistoryTabRequested: {
      root.personalOnly = false
      root.favoritesOnly = false
      root.historyOnly = true
      root.showCatalog(false)
    }
    onFavoritesTabRequested: {
      root.personalOnly = false
      root.historyOnly = false
      root.favoritesOnly = true
      root.showCatalog(false)
    }
    onFavoriteRequested: function(id) {
      if (favoritesProc.running) return
      favoritesProc.command = [root.python, root.script, "favorites", root.favorites.includes(id) ? "remove" : "add", id]
      favoritesProc.running = true
    }
    onSearchRequested: function(query) {
      catalog.resetScroll()
      root.browse(query, 1)
    }
    onPageRequested: function(page) {
      catalog.resetScroll()
      root.browse(root.searchTerm, page)
    }
    onFiltersRequested: function(kind, rating) {
      root.typeFilter = kind
      root.ratingFilter = rating
      catalog.resetScroll()
      if (root.online) root.browse(root.searchTerm, 1)
    }
    onExtraFiltersRequested: function(genre, resolution) {
      root.genreFilter = genre
      root.resolutionFilter = resolution
      catalog.resetScroll()
      if (root.online) root.browse(root.searchTerm, 1)
    }
    onSortRequested: function(sort) {
      root.catalogSort = sort
      catalog.resetScroll()
      root.browse(root.searchTerm, 1)
    }
    onRefreshRequested: {
      catalog.resetScroll()
      root.refreshLibrary()
      if (root.online) root.browse(root.searchTerm, root.page)
    }
    onItemRequested: function(id, local) {
      if (local) root.run("apply", id)
      else {
        const match = root.results.find(item => item.workshopId === id)
        downloadQueue.enqueue(id, match ? match.title : id)
      }
    }
    onOpenSteamRequested: function(id) { root.openSteam(id) }
    onSigninRequested: root.signIntoSteam()
  }

  Process {
    id: languageProc
    running: true
    command: [root.python, root.script, "language"]
    stdout: StdioCollector { id: languageOut }
    onExited: function(code) {
      const language = languageOut.text.trim()
      if (code === 0 && ["system", "en", "ru"].includes(language)) widgetStrings.preference = language
      else root.applyMessage = "configError"
    }
  }

  Process {
    id: scrollProc
    running: true
    command: [root.python, root.script, "scroll-speed"]
    stdout: StdioCollector { id: scrollOut }
    onExited: function(code) {
      if (code !== 0) { root.applyMessage = "configError"; return }
      try { const data = JSON.parse(scrollOut.text); root.mouseScroll = data.mouse; root.touchpadScroll = data.touchpad }
      catch (_) { root.applyMessage = "configError" }
    }
  }

  Process {
    id: scaleProc
    running: true
    command: [root.python, root.script, "ui-scale"]
    stdout: StdioCollector { id: scaleOut }
    onExited: function(code) {
      const percent = scaleOut.text.trim()
      if (code === 0 && ["80", "90", "100", "110", "125"].includes(percent))
        widgetStrings.scalePercent = percent
      else root.applyMessage = "configError"
    }
  }

  Process {
    id: previewProc
    running: true
    command: [root.python, root.script, "preview-mode"]
    stdout: StdioCollector { id: previewOut }
    onExited: function(code) {
      const mode = previewOut.text.trim()
      if (code === 0 && ["always", "hover", "off"].includes(mode)) root.previewMode = mode
      else root.applyMessage = "configError"
    }
  }

  Timer {
    id: profileRetry
    interval: 800
    onTriggered: if (root.catalogOpen && !settingsSaveProc.running) settingsReadProc.running = true
  }

  Process {
    id: settingsReadProc
    onExited: code => {
      if (code === 8) profileRetry.restart()
      else if (code !== 0) root.applyMessage = "configError"
    }
    command: [root.python, root.script, "render-settings", "--profile"]
    stdout: StdioCollector {
      onStreamFinished: {
        if (!text.trim()) return
        try {
          const data = JSON.parse(text)
          root.profileSnapshot = data
          root.sceneOptions = data.options
          root.renderFps = String(data.fps)
          root.renderQuality = data.quality
          root.renderConfigured = !!data.configured
          root.profileBefore = data.before || null
        }
        catch (e) { root.applyMessage = "configError" }
      }
    }
  }

  Process {
    id: settingsSaveProc
    onExited: function(code) {
      if (code !== 0) {
        root.applyMessage = "configError"
        settingsReadProc.running = true
      } else {
        const data = JSON.parse(command[3])
        settingsReadProc.running = true
        root.renderConfigured = data.configured
        root.renderFps = data.fps
        root.renderQuality = data.quality
        root.profileBefore = data.before
        root.sceneOptions = data.options
        root.scheduleFullscreen()
      }
    }
  }

  Process {
    id: favoritesProc
    stdout: StdioCollector { id: favoritesOut }
    onExited: function(code) {
      if (code !== 0) {
        root.applyMessage = "favoritesError"
        return
      }
      try { root.favorites = JSON.parse(favoritesOut.text) }
      catch (_) { root.applyMessage = "favoritesError" }
    }
  }

  Process {
    id: diagnosticProc
    command: root.standalone ? [root.python, root.script, "dependencies", "--json"] : ["/bin/sh", "-c", 'command -v python >/dev/null 2>&1 || exit 127; exec python "$1" dependencies --json', "steam-wallpaper", root.script]
    stdout: StdioCollector { id: diagnosticOut }
    onExited: function(code) {
      if (code !== 0) {
        root.diagnostics = { error: code === 9 ? "configError" : code === 127 ? "diagPython" : "diagError" }
        return
      }
      try {
        root.diagnostics = JSON.parse(diagnosticOut.text)
      } catch (_) {
        root.diagnostics = { error: "diagError" }
      }
    }
  }

  Process {
    id: dependenciesProc
    command: root.standalone ? [root.python, root.script, "dependencies"] : ["/bin/sh", "-c", 'if command -v python >/dev/null 2>&1; then exec python "$1" dependencies; else printf "%s\\n" python; fi', "steam-wallpaper", root.script]
    stdout: StdioCollector {
      onStreamFinished: root.missingDependencies = text.trim().split(/\s+/).filter(Boolean).join(", ")
    }
  }

  Process {
    id: groupsProc
    stdout: StdioCollector { id: groupsOut }
    onExited: function(code) {
      root.groupsFailed = code !== 0
      if (code !== 0) return
      try { root.groups = JSON.parse(groupsOut.text) }
      catch (_) { root.groupsFailed = true }
    }
  }

  Process {
    id: videoProc
    stderr: SplitParser {
      onRead: function(line) {
        if (line.startsWith("capture:")) catalog.captureProgress = Number(line.slice(8))
      }
    }
    stdout: StdioCollector { id: videoResult }
    onExited: function(code) {
      if (command[2] === "trim-video") {
        catalog.optimizedId = code === 0 ? videoResult.text.trim() : ""
        catalog.optimizationMessage = code === 0 ? "optimizedReady" : "trimFailed"
        if (!code) root.refreshLibrary()
        return
      }
      if (command[2] === "optimize" || command[2] === "record-scene") {
        catalog.optimizedId = code === 0 ? videoResult.text.trim() : ""
        if (!code && command[2] === "record-scene") catalog.pendingRecording = catalog.optimizedId
        catalog.optimizationMessage = code === 0 ? "optimizedReady" : code === 11 ? "captureCancelled" : command[2] === "record-scene" ? "recordFailed" : code === 2 ? "noEmbeddedVideo" : "optimizationFailed"
        if (code === 0) root.refreshLibrary()
        return
      }
      if (code !== 0) {
        root.applyMessage = command[2] === "import-video" ? "importFailed" : "removeFailed"
        return
      }
      if (command[2] === "remove-video") {
        root.updateGroups([])
        root.favorites = root.favorites.filter(item => item !== command[3])
        root.historyIds = root.historyIds.filter(item => item !== command[3])
      }
      root.refreshLibrary()
    }
  }

  Process {
    id: listProc
    command: [root.python, root.script, "list"]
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
    id: removalProc
    stdout: StdioCollector { id: removalOut }
    onExited: function(code) {
      if (command.length === 5) {
        root.refreshLibrary()
        videoStorage.refreshCache()
        statusProc.running = true
      }
      if (code) catalog.showRemoval("", null)
      else if (command.length === 4) catalog.showRemoval(command[3], JSON.parse(removalOut.text))
    }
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
    command: [root.python, root.script, "steam-session"]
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
        else if (/^progress:(?:[0-9]{1,2}|unknown)$/.test(line))
          root.downloadProgress = line.slice(9) === "unknown" ? "" : line.slice(9)
      }
    }
    onExited: function(code) {
      root.showDownloadResult(code)
      downloadQueue.finish(code)
      if (code === 8) return
      if (code === 0 || code === 2) root.refreshLibrary()
      if (!root.catalogOpen)
        Quickshell.execDetached([root.omarchy ? "omarchy-notification-send" : "notify-send", "Steam Workshop", widgetStrings.t(root.downloadMessage)])
    }
  }

  property bool fullscreenPending: false
  property int fullscreenRetries: 0

  function scheduleFullscreen() {
    fullscreenRetries = 0
    fullscreenDelay.interval = 250
    fullscreenDelay.restart()
  }

  Process {
    id: fullscreenProc
    command: [root.python, root.script, "fullscreen-sync"]
    onExited: function(code) {
      if (root.standalone && !statusProc.running) statusProc.running = true
      if (root.fullscreenPending) {
        root.fullscreenPending = false
        root.scheduleFullscreen()
        return
      }
      if ([8, 14, 15].includes(code) && root.fullscreenRetries < 3) {
        fullscreenDelay.interval = 500 * (1 << root.fullscreenRetries++)
        fullscreenDelay.restart()
      } else if (code !== 0) root.applyMessage = "fullscreenError"
      else if (root.applyMessage === "fullscreenError") root.applyMessage = ""
    }
  }

  Connections {
    target: Hyprland
    function onRawEvent(event) {
      if (event && ["fullscreen", "workspace", "workspacev2", "movewindowv2", "closewindow",
          "moveworkspacev2", "activespecial", "activespecialv2", "monitorremoved",
          "monitoradded", "monitoraddedv2", "configreloaded"].includes(event.name))
        root.scheduleFullscreen()
    }
  }

  Timer {
    id: fullscreenDelay
    interval: 650
    running: true
    onTriggered: {
      // applyProc schedules a fresh snapshot on exit. Coalesce events while
      // fullscreen-sync is working instead of polling for lock release.
      if (applyProc.running || catalog.benchmarkSwitching) return
      if (fullscreenProc.running) root.fullscreenPending = true
      else fullscreenProc.running = true
    }
  }

  Process {
    id: resourceProc
    command: [root.python, root.script, "resources"]
    stdout: StdioCollector { id: resourceOutput }
    onExited: function(code) {
      try {
        catalog.resources = code === 0 && root.catalogOpen ? JSON.parse(resourceOutput.text) : {}
      } catch (_) { catalog.resources = {} }
    }
  }

  Timer {
    running: root.catalogOpen
    interval: 5000
    repeat: true
    triggeredOnStart: true
    onTriggered: if (!resourceProc.running) resourceProc.running = true
    onRunningChanged: if (!running) catalog.resources = {}
  }

  Process {
    id: statusProc
    running: true
    command: [root.python, root.script, "status", "--json"]
    stdout: StdioCollector {
      onStreamFinished: {
        try {
          const status = JSON.parse(text)
          root.monitorLayoutActive = !!status.monitorLayout
          root.activeId = status.active
          root.recoveryPending = !!status.retry
          if (root.historyIds.join(",") !== status.history.join(","))
            root.historyIds = status.history
        } catch (_) {
          root.activeId = ""
        }
      }
    }
    onExited: function(code) {
      if (code !== 0) root.activeId = ""
    }
  }

  Timer {
    interval: root.recoveryPending ? 30000 : 10000
    repeat: true
    running: root.activeId !== "" || root.recoveryPending
    onTriggered: {
      if (!statusProc.running && !applyProc.running && !catalog.benchmarkSwitching) statusProc.running = true
    }
  }

  Process {
    id: applyProc
    stdout: SplitParser {
      onRead: function(line) {
        if (line === "video-stage:converting") root.applyStage = "converting"
        else if (line === "video-stage:done") root.applyStage = ""
        else if (/^video-progress:(?:[0-9]{1,3}|unknown)$/.test(line))
          root.applyProgress = line.slice(15) === "unknown" ? "" : line.slice(15)
      }
    }
    onExited: function(code) {
      if (command[2] === "schedule-tick" && !scheduleProc.running) {
        scheduleProc.command = [root.python, root.script, "schedule"]
        scheduleProc.running = true
      }
      if (command[2] === "playlist-tick" && !playlistProc.running) {
        playlistProc.command = [root.python, root.script, "playlist"]
        playlistProc.running = true
      }
      if (command[2] === "theme-tick" && !themeBindingProc.running) {
        themeBindingProc.command = [root.python, root.script, "theme-bindings"]
        themeBindingProc.running = true
      }
      root.applyStage = ""
      root.applyProgress = ""
      root.applyId = ""
      root.scheduleFullscreen()
      const action = command[2]
      const automatic = ["playlist-tick", "schedule-tick", "theme-tick"].includes(action)
      const repeatedFailure = automatic && root.automaticFailures[action]?.code === code
      if (automatic) {
        const failures = Object.assign({}, root.automaticFailures)
        if (code && code !== 8)
          failures[action] = {code: code, retryAt: Date.now() + 60000}
        else
          delete failures[action]
        root.automaticFailures = failures
      }
      root.applyMessage = code === 0 || (automatic && code === 8) ? "" : code === 2 ? "unsupported"
        : code === 6 ? "rendererMissing" : code === 7 ? "chooseWallpaper" : code === 9 ? "configError"
        : code === 10 ? "rendererOptionsUnsupported" : code === 11 ? "cancelled"
        : code === 12 ? "videoTimeout" : code === 13 ? "favoritesEmpty"
        : code === 14 ? "playbackFailed" : code === 15 ? "omarchyUnavailable"
        : code === 16 ? "wallpaperMissing" : code === 17 ? "backgroundDisabled" : "error"
      statusProc.running = true
      videoStorage.refreshCache()
      if (root.applyMessage && !root.catalogOpen && !repeatedFailure)
        Quickshell.execDetached([root.omarchy ? "omarchy-notification-send" : "notify-send", "Steam Workshop", widgetStrings.t(root.applyMessage)])
    }
  }

  Process {
    id: backgroundWatcher
    running: root.omarchy
    command: [root.python, decodeURIComponent(String(Qt.resolvedUrl("core/background_watch.py")).replace(/^file:\/\//, "")), root.backgroundDir]
    stdout: SplitParser {
      onRead: function(filename) {
        if (filename === "background" && !applyProc.running && !catalog.benchmarkSwitching) {
          statusProc.running = true
          if (!fullscreenProc.running) root.scheduleFullscreen()
        }
      }
    }
  }

  Timer {
    interval: 30000
    repeat: true
    running: root.omarchy
    onTriggered: {
      if (!backgroundWatcher.running) {
        backgroundWatcher.running = true
        if (!statusProc.running && !applyProc.running && !catalog.benchmarkSwitching) statusProc.running = true
      }
    }
  }
}
