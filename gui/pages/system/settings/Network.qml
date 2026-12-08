import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Settings > Network: how the app connects.  Nothing is kept until Save; Test
// tries what the form holds.
ColumnLayout {
    id: root
    property var page: null
    readonly property var part: page ? page.parts.network : null
    readonly property var v: part ? part.netVars : ({})
    readonly property var sit: part ? part.vars._net_situation_var : null
    readonly property var blurbs: part ? part.blurbs : ({})
    spacing: Ui.s4

    Section {
        iconName: "wifi"
        title: qsTr("advanced_settings.right_now")
        Label { text: root.part ? root.part.now : ""; font.weight: Font.DemiBold; Layout.fillWidth: true }
        Hint { text: root.part ? root.part.systemSetting : ""; visible: text !== ""; Layout.fillWidth: true }
        Flow {
            Layout.fillWidth: true
            spacing: Ui.s2
            Button { kind: "primary"; iconName: "save"; text: qsTr("btn.save"); onClicked: root.part.save() }
            Button { iconName: "activity"; text: qsTr("advanced_settings.test_the_connection"); onClicked: root.part.test() }
            Button { kind: "ghost"; iconName: "rotate-ccw"; text: qsTr("advanced_settings.reset_everything"); onClicked: root.part.resetAll() }
        }
        StatusLine { part: root.part }
    }

    TailsBox { part: root.part ? root.part.tailsPart : null }

    Section {
        iconName: "globe"
        title: qsTr("advanced_settings.how_should_the_app_connect")
        Situation {
            value: "auto"; variable: root.sit; part: root.part
            text: qsTr("advanced_settings.automatic_follow_this_computer_s_settings")
            detail: root.blurbs.auto || ""
        }
        Situation {
            value: "direct"; variable: root.sit; part: root.part
            text: qsTr("advanced_settings.no_proxy_connect_directly")
            detail: root.blurbs.direct || ""
        }
        Situation {
            value: "app"; variable: root.sit; part: root.part
            text: qsTr("advanced_settings.a_proxy_app_on_this_computer")
            detail: qsTr("advanced_settings.clash_v2rayn_shadowsocks_nekoray_hiddify_privoxy")
            RowLayout {
                spacing: Ui.s2
                Layout.fillWidth: true
                Choice {
                    variable: root.part ? root.part.vars._net_app_var : null
                    model: root.part ? root.part.appChoices : []
                    Layout.fillWidth: true
                    onActivated: root.part.choose("app")
                }
                Button { iconName: "search"; text: qsTr("advanced_settings.find"); onClicked: root.part.findLocal() }
            }
            Hint { text: root.part ? root.part.foundText : ""; visible: text !== "" }
            Repeater {
                model: root.part ? root.part.found : []
                delegate: Button {
                    required property var modelData
                    kind: "ghost"
                    small: true
                    iconName: "plug"
                    text: modelData.text
                    onClicked: root.part.useLocal(modelData.scheme, modelData.port)
                }
            }
        }
        Situation {
            value: "tor"; variable: root.sit; part: root.part
            text: qsTr("advanced_settings.tor")
            detail: qsTr("advanced_settings.everything_goes_through_tor_and_nothing_goes")
            Choice {
                variable: root.part ? root.part.vars._net_tor_var : null
                model: root.part ? root.part.torChoices : []
                Layout.fillWidth: true
                onActivated: root.part.choose("tor")
            }
        }
        Situation {
            value: "custom"; variable: root.sit; part: root.part
            text: qsTr("advanced_settings.my_own_proxy_details_below")
        }
        Situation {
            value: "offline"; variable: root.sit; part: root.part
            text: qsTr("advanced_settings.offline_never_use_the_network")
            detail: root.blurbs.offline || ""
        }
    }

    Section {
        iconName: "plug"
        title: qsTr("advanced_settings.your_own_proxy")
        hint: qsTr("advanced_settings.proxies_that_sign_you_in_automatically_with")
        GridLayout {
            Layout.fillWidth: true
            columns: width > 620 ? 6 : 2
            columnSpacing: Ui.s2
            rowSpacing: Ui.s2
            Label { text: qsTr("mixer.track_type_col") }
            Choice { variable: root.v["network.proxy_scheme"]; model: root.part ? root.part.schemes() : []; implicitWidth: 130 }
            Label { text: qsTr("advanced_settings.address") }
            Field { variable: root.v["network.proxy_host"]; Layout.fillWidth: true; mono: true }
            Label { text: qsTr("advanced_settings.port") }
            Field { variable: root.v["network.proxy_port"]; implicitWidth: 90; mono: true }
            Label { text: qsTr("advanced_settings.username") }
            Field { variable: root.v["network.proxy_user"]; implicitWidth: 130 }
            Label { text: qsTr("advanced_settings.password") }
            Field { variable: root.v["network.proxy_pass"]; Layout.fillWidth: true; echoMode: TextInput.Password }
        }
        Check { text: qsTr("advanced_settings.strict_never_connect_without_this_proxy_for"); variable: root.v["network.strict"]; Layout.fillWidth: true }
        RowLayout {
            spacing: Ui.s2
            Label { text: qsTr("advanced_settings.when_a_site_blocks_tor_retry_through") }
            Field { variable: root.v["network.tor_retries"]; implicitWidth: 70; mono: true }
            Label { text: qsTr("advanced_settings.times_0_off") }
        }
    }

    Section {
        iconName: "lock"
        title: qsTr("advanced_settings.security_certificates")
        hint: qsTr("advanced_settings.security_products_such_as_zscaler_netskope_or")
        Check { text: qsTr("advanced_settings.trust_this_computer_s_certificates_needed_on"); variable: root.v["network.system_certs"]; Layout.fillWidth: true }
        FormRow {
            label: qsTr("advanced_settings.extra_certificate_file_pem")
            labelWidth: 230
            Field { variable: root.v["network.extra_ca"]; Layout.fillWidth: true }
            Button { iconName: "folder-open"; text: qsTr("scene_detect.choose"); onClicked: root.part.chooseCertificate() }
        }
        Check { text: qsTr("advanced_settings.check_certificates_at_all_turning_this_off"); variable: root.v["network.verify_ssl"]; Layout.fillWidth: true }
    }

    Section {
        iconName: "copy"
        title: qsTr("advanced_settings.mirrors_when_download_sites_are_blocked")
        hint: qsTr("advanced_settings.downloads_are_checked_against_fixed_sha_256")
        FormRow {
            label: qsTr("advanced_settings.speech_models_hugging_face_mirror")
            labelWidth: 300
            SuggestField { variable: root.v["network.hf_mirror"]; suggestions: root.part ? root.part.suggestions("network.hf_mirror") : []; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("advanced_settings.github_download_prefix")
            labelWidth: 300
            SuggestField { variable: root.v["network.github_mirror"]; suggestions: root.part ? root.part.suggestions("network.github_mirror") : []; Layout.fillWidth: true }
        }
    }

    Section {
        iconName: "network"
        title: qsTr("advanced_settings.connection_details")
        hint: qsTr("advanced_settings.the_local_address_only_helps_where_the")
        Repeater {
            model: root.part ? root.part.details : []
            delegate: FormRow {
                id: detail
                required property var modelData
                label: modelData.label
                labelWidth: 300
                SuggestField {
                    variable: root.v[detail.modelData.key]
                    suggestions: detail.modelData.key === "network.source_address" ? (root.part ? root.part.addresses : [])
                               : root.part ? root.part.suggestions(detail.modelData.key) : []
                    Layout.fillWidth: true
                }
            }
        }
        RowLayout {
            spacing: Ui.s3
            Label { text: qsTr("advanced_settings.internet_protocol") }
            Choice { variable: root.v["network.ip_version"]; model: root.part ? root.part.suggestions("network.ip_version") : []; implicitWidth: 110 }
            Check { text: qsTr("advanced_settings.allow_plain_unencrypted_http"); variable: root.v["network.allow_http"] }
        }
    }
}
