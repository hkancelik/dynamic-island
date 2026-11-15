import QtQuick
import QtQuick.Layouts

// Yapay Zekâ Kotaları: Claude Code (5 saatlik oturum + haftalık kota) ve Antigravity (5 saatlik dönem + 7 günlük havuz).
Item {
    id: page

    property var sh
    readonly property var q: sh.quotas || ({})
    readonly property bool ok: q.ok === true
    readonly property var cc: q.claude || ({})
    readonly property var ag: q.antigravity || ({})

    property bool refreshing: false

    function triggerRefresh() {
        if (refreshing) return
        refreshing = true
        refreshTimer.restart()
        sh.send("quotas_refresh")
    }

    Timer {
        id: refreshTimer
        interval: 5000
        repeat: false
        onTriggered: {
            page.refreshing = false
        }
    }

    onQChanged: {
        if (page.refreshing) {
            page.refreshing = false
            refreshTimer.stop()
            sh.toast(sh.t("Kotalar yenilendi"), "dialog-ok-apply")
        }
    }

    function barColor(pct, baseColor) {
        if (pct >= 90) return "#ff453a"
        if (pct >= 75) return "#ff9f0a"
        return baseColor
    }

    function resetLeftText(resetMs) {
        if (!resetMs || resetMs <= 0) return sh.t("Hazır")
        var diffSec = Math.max(0, Math.floor((resetMs - sh.nowMs) / 1000))
        if (diffSec <= 0) return sh.t("Hazır")
        var d = Math.floor(diffSec / 86400)
        var h = Math.floor((diffSec % 86400) / 3600)
        var m = Math.max(1, Math.floor((diffSec % 3600) / 60))
        var dur = d > 0 ? sh.t("%1 g.short").arg(d) + " " + sh.t("%1 sa.short").arg(h)
                : h > 0 ? sh.t("%1 sa %2 dk").arg(h).arg(m)
                : sh.t("%1 dk").arg(m)
        return sh.t("%1 kaldı").arg(dur)
    }

    function weeklyResetText(resetMs) {
        if (!resetMs || resetMs <= 0) return ""
        var dt = new Date(resetMs)
        return sh.locale.toString(dt, "ddd HH:mm")
    }

    // yok / kapalı / yükleniyor
    Column {
        visible: !page.ok
        anchors.centerIn: parent
        spacing: 8
        Ico {
            anchors.horizontalCenter: parent.horizontalCenter
            size: 32
            source: sh.ic("isle-sparkle-symbolic")
            tint: Qt.rgba(1, 1, 1, 0.55)
        }
        Text {
            renderType: Text.CurveRendering
            font.family: "Inter"
            anchors.horizontalCenter: parent.horizontalCenter
            text: page.q.off ? sh.t("Kotalar kapalı") : page.q.error ? sh.t("Kota verisi alınamadı") : sh.t("Yükleniyor…")
            color: Qt.rgba(1, 1, 1, 0.72)
            font.pixelSize: 13
            font.weight: Font.DemiBold
        }
        Text {
            visible: !!page.q.off
            renderType: Text.CurveRendering
            font.family: "Inter"
            anchors.horizontalCenter: parent.horizontalCenter
            text: sh.t("Ayarlar → Genel → Yapay zekâ kotaları")
            color: Qt.rgba(1, 1, 1, 0.62)
            font.pixelSize: 11
        }
        Rectangle {
            visible: !page.q.off && !page.ok
            anchors.horizontalCenter: parent.horizontalCenter
            width: 86
            height: 26
            radius: 13
            color: errMa.pressed ? Qt.rgba(1, 1, 1, 0.22) : (errMa.containsMouse ? Qt.rgba(1, 1, 1, 0.12) : Qt.rgba(1, 1, 1, 0.06))
            border.width: 1
            border.color: errMa.containsMouse ? Qt.rgba(1, 1, 1, 0.25) : Qt.rgba(1, 1, 1, 0.1)

            Row {
                anchors.centerIn: parent
                spacing: 5
                Ico {
                    size: 11
                    source: sh.ic("isle-reset")
                    tint: "white"
                    transformOrigin: Item.Center
                    NumberAnimation on rotation {
                        running: page.refreshing
                        from: 0
                        to: 360
                        duration: 700
                        loops: Animation.Infinite
                    }
                }
                Text {
                    renderType: Text.CurveRendering
                    font.family: "Inter"
                    text: sh.t("Yenile")
                    color: "white"
                    font.pixelSize: 11
                    font.weight: Font.Medium
                }
            }

            MouseArea {
                id: errMa
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: page.triggerRefresh()
            }
        }
    }

    component QuotaCard: GlassCard {
        id: card
        sh: page.sh
        property string title
        property string sub
        property string iconSource
        property int iconSize: 18
        property color badgeBg: "#2a1c16"
        property color baseAccent: "#D97757"
        property color subAccent: "#8e8e93"
        property bool active: true
        property int sessionPct: 0
        property string resetText: ""
        property string bar1Title: ""
        property string bar1Right: ""
        property string bar2Title: ""
        property string bar2Right: ""
        property int weeklyPct: 0

        readonly property color mainColor: page.barColor(sessionPct, baseAccent)
        readonly property color weekColor: page.barColor(weeklyPct, subAccent)

        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.preferredWidth: 1
        clip: true

        ColumnLayout {
            anchors.fill: parent
            anchors.leftMargin: 14
            anchors.rightMargin: 14
            anchors.topMargin: 11
            anchors.bottomMargin: 12
            spacing: 8

            // Üst Başlık: Logo + İsim/Plan + Yüzde/Sıfırlanma
            RowLayout {
                Layout.fillWidth: true
                spacing: 10

                Rectangle {
                    Layout.preferredWidth: 34
                    Layout.preferredHeight: 34
                    radius: 17
                    color: card.badgeBg
                    border.width: 1
                    border.color: Qt.rgba(1, 1, 1, 0.1)

                    Image {
                        anchors.centerIn: parent
                        width: card.iconSize
                        height: card.iconSize
                        sourceSize: Qt.size(card.iconSize * 2, card.iconSize * 2)
                        source: card.iconSource
                        smooth: true
                    }
                }

                Column {
                    Layout.fillWidth: true
                    spacing: 1
                    RowLayout {
                        spacing: 6
                        Text {
                            renderType: Text.CurveRendering
                            font.family: "Inter"
                            text: card.title
                            color: "white"
                            font.pixelSize: 13
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                        }
                        Rectangle {
                            id: refreshIconBtn
                            Layout.preferredWidth: 20
                            Layout.preferredHeight: 20
                            radius: 10
                            color: btnMa.pressed ? Qt.rgba(1, 1, 1, 0.25) : (btnMa.containsMouse ? Qt.rgba(1, 1, 1, 0.14) : Qt.rgba(1, 1, 1, 0.06))
                            border.width: 1
                            border.color: btnMa.containsMouse ? Qt.rgba(1, 1, 1, 0.25) : Qt.rgba(1, 1, 1, 0.1)

                            Ico {
                                anchors.centerIn: parent
                                size: 12
                                source: sh.ic("isle-reset")
                                tint: btnMa.containsMouse || page.refreshing ? "white" : Qt.rgba(1, 1, 1, 0.7)
                                transformOrigin: Item.Center

                                NumberAnimation on rotation {
                                    running: page.refreshing
                                    from: 0
                                    to: 360
                                    duration: 700
                                    loops: Animation.Infinite
                                }
                            }

                            MouseArea {
                                id: btnMa
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: page.triggerRefresh()
                            }
                        }
                    }
                    Text {
                        renderType: Text.CurveRendering
                        font.family: "Inter"
                        width: parent.width
                        text: card.sub
                        color: Qt.rgba(1, 1, 1, 0.58)
                        font.pixelSize: 11
                        elide: Text.ElideRight
                    }
                }

                Column {
                    Layout.alignment: Qt.AlignRight | Qt.AlignTop
                    spacing: 0
                    Text {
                        renderType: Text.CurveRendering
                        font.family: "Inter"
                        anchors.right: parent.right
                        text: card.active ? sh.pct(card.sessionPct) : "—"
                        color: card.sessionPct >= 80 ? card.mainColor : "white"
                        font.pixelSize: 20
                        font.weight: Font.DemiBold
                        font.letterSpacing: -0.5
                        font.features: { "tnum": 1 }
                    }
                    Text {
                        renderType: Text.CurveRendering
                        font.family: "Inter"
                        anchors.right: parent.right
                        text: card.resetText
                        color: Qt.rgba(1, 1, 1, 0.58)
                        font.pixelSize: 11
                        font.features: { "tnum": 1 }
                    }
                }
            }

            Item { Layout.fillHeight: true }

            // Çubuk 1: 5 Saatlik Dönem
            Column {
                Layout.fillWidth: true
                spacing: 4
                RowLayout {
                    width: parent.width
                    Text {
                        renderType: Text.CurveRendering
                        font.family: "Inter"
                        text: card.bar1Title
                        color: Qt.rgba(1, 1, 1, 0.68)
                        font.pixelSize: 11
                    }
                    Item { Layout.fillWidth: true }
                    Text {
                        renderType: Text.CurveRendering
                        font.family: "Inter"
                        text: card.bar1Right
                        color: Qt.rgba(1, 1, 1, 0.9)
                        font.pixelSize: 11
                        font.weight: Font.Medium
                        font.features: { "tnum": 1 }
                    }
                }
                Rectangle {
                    width: parent.width
                    height: 6
                    radius: 3
                    color: Qt.rgba(1, 1, 1, 0.14)
                    Rectangle {
                        width: parent.width * Math.max(0, Math.min(1, card.sessionPct / 100))
                        height: parent.height
                        radius: 3
                        color: card.mainColor
                        Behavior on width { NumberAnimation { duration: 360; easing.type: Easing.OutCubic } }
                        Behavior on color { ColorAnimation { duration: 240 } }
                    }
                }
            }

            // Çubuk 2: Haftalık / 7 Günlük Havuz
            Column {
                Layout.fillWidth: true
                spacing: 4
                RowLayout {
                    width: parent.width
                    Text {
                        renderType: Text.CurveRendering
                        font.family: "Inter"
                        text: card.bar2Title
                        color: Qt.rgba(1, 1, 1, 0.68)
                        font.pixelSize: 11
                    }
                    Item { Layout.fillWidth: true }
                    Text {
                        renderType: Text.CurveRendering
                        font.family: "Inter"
                        text: card.bar2Right
                        color: card.weeklyPct >= 85 ? card.weekColor : Qt.rgba(1, 1, 1, 0.78)
                        font.pixelSize: 11
                        font.weight: card.weeklyPct >= 85 ? Font.DemiBold : Font.Normal
                        font.features: { "tnum": 1 }
                    }
                }
                Rectangle {
                    width: parent.width
                    height: 4
                    radius: 2
                    color: Qt.rgba(1, 1, 1, 0.14)
                    Rectangle {
                        width: parent.width * Math.max(0, Math.min(1, card.weeklyPct / 100))
                        height: parent.height
                        radius: 2
                        color: card.weekColor
                        Behavior on width { NumberAnimation { duration: 360; easing.type: Easing.OutCubic } }
                        Behavior on color { ColorAnimation { duration: 240 } }
                    }
                }
            }
        }

        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: page.triggerRefresh()
        }
    }

    RowLayout {
        visible: page.ok
        anchors.fill: parent
        spacing: 10

        // Sol Kart: Claude Code
        QuotaCard {
            title: "Claude Code"
            sub: page.cc.ok ? (page.cc.plan || "Pro") + " · " + sh.t("5s Oturum") : sh.t("Bağlı değil")
            iconSource: sh.ic("isle-claude")
            iconSize: 18
            badgeBg: "#2a1c16"
            baseAccent: "#D97757"
            subAccent: "#a0a0a8"
            active: page.cc.ok === true
            sessionPct: page.cc.sessionPct || 0
            resetText: page.cc.ok ? page.resetLeftText(page.cc.sessionReset) : ""
            bar1Title: sh.t("5 Saatlik Dönem")
            bar1Right: page.cc.ok ? sh.t("kalan %1").arg(sh.pct(Math.max(0, 100 - (page.cc.sessionPct || 0)))) : "—"
            bar2Title: sh.t("Haftalık Kota")
            bar2Right: {
                if (!page.cc.ok) return "—"
                var w = sh.pct(page.cc.weeklyPct || 0)
                var rt = page.weeklyResetText(page.cc.weeklyReset)
                return rt ? w + " · " + rt : w
            }
            weeklyPct: page.cc.weeklyPct || 0
        }

        // Sağ Kart: Antigravity
        QuotaCard {
            title: "Antigravity"
            sub: page.ag.ok ? (page.ag.plan || "Pro") + " · " + sh.t("5s Oturum") : sh.t("Bağlı değil")
            iconSource: sh.ic("isle-antigravity")
            iconSize: 20
            badgeBg: "#181b22"
            baseAccent: "#4285f4"
            subAccent: "#34a853"
            active: page.ag.ok === true
            sessionPct: page.ag.sessionPct || 0
            resetText: page.ag.ok ? page.resetLeftText(page.ag.sessionReset) : ""
            bar1Title: sh.t("5 Saatlik Dönem")
            bar1Right: page.ag.ok ? sh.t("kalan %1").arg(sh.pct(Math.max(0, 100 - (page.ag.sessionPct || 0)))) : "—"
            bar2Title: sh.t("7 Günlük Havuz")
            bar2Right: page.ag.ok ? sh.t("%1 / %2 istek").arg(page.ag.weeklyUsed || 0).arg(page.ag.weeklyLimit || 500) : "—"
            weeklyPct: page.ag.weeklyPct || 0
        }
    }
}
