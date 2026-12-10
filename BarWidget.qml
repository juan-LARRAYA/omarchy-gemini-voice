import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "juanlarraya.gemini-voice"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  property bool voiceActive: false
  property bool voiceMuted: false
  property string phase: "idle"
  property real level: 0
  property string userTranscript: ""
  property string assistantTranscript: ""
  property string activeTool: ""
  property string workerStep: ""
  property string errorText: ""
  property bool popupOpen: false

  Commons.Translations {
    id: strings
    directory: Qt.resolvedUrl("i18n")
  }

  function close() {
    popupOpen = false
  }

  // Strip control characters and clamp length for Text.PlainText display sinks
  // (WidgetButton, Bar tooltip, Button, and local Text all use Text.PlainText).
  function clampText(raw, maxLen) {
    var s = String(raw === undefined || raw === null ? "" : raw)
    s = s.replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, " ")
    s = s.replace(/\s+/g, " ").trim()
    if (maxLen && s.length > maxLen) s = s.slice(0, maxLen - 1) + "…"
    return s
  }

  readonly property string runtimeDir: {
    var d = String(Quickshell.env("XDG_RUNTIME_DIR") || "")
    return d.indexOf("/") === 0 ? d : ""
  }

  readonly property string enginePath: {
    var u = String(Qt.resolvedUrl("bin/omarchy-gemini-voice.mjs"))
    if (u.indexOf("file://") === 0) {
      try {
        u = decodeURIComponent(u.slice(7))
      } catch (e) {
        return ""
      }
    }
    if (u.indexOf("/") !== 0 || u.indexOf("\u0000") !== -1) return ""
    return u
  }

  function runAction(action) {
    if (action !== "toggle" && action !== "start" && action !== "stop" && action !== "mute") return
    if (!enginePath) return
    var escaped = "'" + enginePath.replace(/'/g, "'\\''") + "'"
    root.bar.run("node " + escaped + " " + action)
  }

  function resetState() {
    voiceActive = false
    voiceMuted = false
    phase = "idle"
    level = 0
    userTranscript = ""
    assistantTranscript = ""
    activeTool = ""
    workerStep = ""
    errorText = ""
  }

  readonly property string phaseLabel: {
    if (!voiceActive) return strings.t("phase.inactive")
    if (voiceMuted) return strings.t("phase.muted")
    if (phase === "connecting") return strings.t("phase.connecting")
    if (phase === "listening") return strings.t("phase.listening")
    if (phase === "thinking") return strings.t("phase.thinking")
    if (phase === "acting") return activeTool ? clampText(activeTool, 22) : strings.t("phase.acting")
    if (phase === "speaking") return strings.t("phase.speaking")
    if (phase === "error") return strings.t("phase.error")
    return strings.t("phase.active")
  }

  readonly property string barText: {
    if (!voiceActive) return "󰍬"
    if (voiceMuted) return "󰍭 " + phaseLabel
    if (phase === "speaking") return "󰔊 " + phaseLabel
    if (phase === "acting") return "󰒓 " + phaseLabel
    if (phase === "thinking") return "󰧑 " + phaseLabel
    return "󰍬 " + phaseLabel
  }

  function applyJson(raw) {
    if (!raw || !raw.trim() || raw.length > 16384) {
      resetState()
      return
    }
    try {
      var data = JSON.parse(raw)
      if (!data || typeof data !== "object" || Array.isArray(data)) {
        resetState()
        return
      }
      var validPhases = { idle: 1, connecting: 1, listening: 1, thinking: 1, acting: 1, speaking: 1, error: 1 }
      var p = String(data.phase || "idle")
      if (!validPhases[p]) p = "idle"
      voiceActive = Boolean(data.active)
      voiceMuted = Boolean(data.muted)
      phase = voiceActive ? p : (p === "error" ? "error" : "idle")
      level = typeof data.level === "number" && isFinite(data.level) ? Math.max(0, Math.min(1, data.level)) : 0
      userTranscript = clampText(data.userTranscript, 240)
      assistantTranscript = clampText(data.assistantTranscript, 320)
      activeTool = clampText(data.activeTool, 48)
      workerStep = data.worker && data.worker.running ? clampText(data.worker.step, 80) : ""
      errorText = clampText(data.error, 200)
    } catch (e) {
      resetState()
    }
  }

  FileView {
    id: stateFile
    path: root.runtimeDir ? (root.runtimeDir + "/omarchy-gemini-voice.json") : ""
    watchChanges: root.runtimeDir !== ""
    printErrors: false
    onFileChanged: reload()
    onLoaded: root.applyJson(text())
    onLoadFailed: root.applyJson("")
  }

  Timer {
    interval: 1200
    running: root.runtimeDir !== ""
    onTriggered: stateFile.reload()
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.barText
    active: root.voiceActive
    tooltipText: root.voiceActive
      ? strings.t("tooltip.active").arg(root.clampText(root.phaseLabel, 32))
      : strings.t("tooltip.idle")
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.RightButton) {
        root.popupOpen = !root.popupOpen
      } else {
        root.runAction("toggle")
      }
    }
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(340))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)

    Column {
      id: column
      width: parent.width
      spacing: Style.space(8)

      Rectangle {
        width: parent.width
        height: Style.space(108)
        radius: Style.space(8)
        clip: true
        color: "transparent"

        Image {
          anchors.fill: parent
          source: Qt.resolvedUrl("preview.png")
          fillMode: Image.PreserveAspectCrop
          asynchronous: true
          smooth: true
        }
      }

      Text {
        textFormat: Text.PlainText
        text: strings.t("card.title").arg(root.phaseLabel)
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.subtitle
        font.bold: true
      }

      Row {
        spacing: Style.space(8)

        Button {
          text: root.voiceActive ? strings.t("button.stop") : strings.t("button.start")
          onClicked: root.runAction("toggle")
        }

        Button {
          visible: root.voiceActive
          text: root.voiceMuted ? strings.t("button.unmute") : strings.t("button.mute")
          onClicked: root.runAction("mute")
        }
      }

      Text {
        visible: root.activeTool !== ""
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: strings.t("card.action").arg(root.activeTool)
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }

      Text {
        visible: root.workerStep !== ""
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: strings.t("card.agent").arg(root.workerStep)
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }

      Text {
        visible: root.userTranscript !== ""
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: strings.t("card.you").arg(root.userTranscript)
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }

      Text {
        visible: root.assistantTranscript !== ""
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: strings.t("card.assistant").arg(root.assistantTranscript)
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }

      Text {
        visible: root.errorText !== ""
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: strings.t("card.error").arg(root.errorText)
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }

      Text {
        visible: root.errorText !== "" && root.errorText.toLowerCase().indexOf("key") !== -1
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: strings.t("card.setup")
        color: Commons.Color.popups.text
        opacity: 0.85
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }

      Text {
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: strings.t("card.hint")
        color: Commons.Color.popups.text
        opacity: 0.72
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }
    }
  }
}
