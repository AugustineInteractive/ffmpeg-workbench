import QtQuick
import QtQuick.Layouts
import WbCore
import Wb

// Auto-Subtitles: speech to subtitles (or animated word captions), on this computer.
PageView {
    id: root
    subtitle: qsTr("auto_subs.turn_speech_into_subtitles_with_whisper_runs")

    Section {
        FileRow { box: page.parts.src_row; label: qsTr("common.source_video") }
    }

    Section {
        iconName: "audio-lines"
        title: qsTr("auto_subs.speech_recognition")
        FormRow {
            label: qsTr("common.model")
            labelWidth: 190
            Choice { variable: page.parts.models.modelVar; model: page.parts.models.labels; Layout.fillWidth: true }
            Button {
                iconName: "download"
                text: page.parts.models.buttonText
                enabled: page.parts.models.canDownload
                onClicked: page.parts.models.download()
            }
        }
        Hint { text: page.parts.models.status; Layout.fillWidth: true; Layout.leftMargin: 190 + Ui.s3 }
        FormRow {
            label: qsTr("auto_subs.spoken_language")
            labelWidth: 190
            Choice { variable: page.vars.lang_var; model: page.languageChoices; Layout.preferredWidth: 300 }
        }
        Check { text: qsTr("auto_subs.translate_the_subtitles_into_english"); variable: page.vars.translate_var; Layout.leftMargin: 190 + Ui.s3 }
        RowLayout {
            Layout.fillWidth: true
            spacing: Ui.s3
            Slider { label: qsTr("auto_subs.max_characters_line"); variable: page.vars.maxlen_var; from: 0; to: 80; step: 1; Layout.preferredWidth: 360 }
            Hint { text: qsTr("auto_subs.0_whole_sentences_32_42_suits_most"); Layout.fillWidth: true; Layout.alignment: Qt.AlignBottom }
        }
        FormRow {
            label: qsTr("auto_subs.names_terms")
            labelWidth: 190
            Field { variable: page.vars.prompt_var; Layout.fillWidth: true; placeholderText: qsTr("auto_subs.optional_helps_spelling") }
        }
        FormRow {
            label: qsTr("loudness.audio_track")
            labelWidth: 190
            Choice { variable: page.vars.track_var; model: page.trackChoices; Layout.fillWidth: true }
        }
        FormRow {
            label: qsTr("auto_subs.only_part")
            labelWidth: 190
            SpanFields { span: page.parts.part; Layout.fillWidth: true }
        }
        Hint { text: qsTr("auto_subs.only_part_hint"); Layout.fillWidth: true; Layout.leftMargin: 190 + Ui.s3 }
    }

    Section {
        iconName: "file-output"
        title: qsTr("section.output")
        FormRow {
            label: qsTr("common.format")
            labelWidth: 150
            Choice { variable: page.vars.fmt_var; model: page.formatChoices; Layout.fillWidth: true }
        }
        ColumnLayout {
            visible: page.wordsChosen
            Layout.fillWidth: true
            spacing: Ui.s2
            Heading { text: qsTr("auto_subs.caption_style"); font.pixelSize: Ui.text }
            GridLayout {
                Layout.fillWidth: true
                columns: 2
                columnSpacing: Ui.s3
                rowSpacing: Ui.s2
                Label { text: qsTr("auto_subs.style") }
                Choice { variable: page.parts.words.styleVars.word_style_var; model: page.parts.words.choices.styles; Layout.preferredWidth: 340 }
                Label { text: qsTr("auto_subs.font") }
                RowLayout {
                    spacing: Ui.s3
                    Choice { variable: page.parts.words.styleVars.word_font_var; model: page.parts.words.choices.fonts }
                    Slider { label: qsTr("intro_maker.font_size_label"); variable: page.parts.words.styleVars.word_size_var; from: 32; to: 140; step: 1; Layout.preferredWidth: 220 }
                }
                Label { text: qsTr("auto_subs.colours") }
                RowLayout {
                    spacing: Ui.s2
                    ColourButton { colour: page.parts.words.styleParts.colour }
                    ColourButton { colour: page.parts.words.styleParts.highlight }
                    Hint { text: qsTr("auto_subs.text_and_highlight") }
                }
                Label { text: qsTr("auto_subs.position") }
                Flow {
                    Layout.fillWidth: true
                    spacing: Ui.s3
                    Choice { variable: page.parts.words.styleVars.word_pos_var; model: page.parts.words.choices.positions; implicitWidth: 140 }
                    Slider { label: qsTr("auto_subs.words_per_caption"); variable: page.parts.words.styleVars.word_count_var; from: 1; to: 6; step: 1; width: 220 }
                    Check { text: qsTr("auto_subs.all_caps"); variable: page.parts.words.styleVars.word_caps_var; height: Ui.control }
                }
            }
            EncoderBox { encoder: page.parts.words.styleParts.encoder; Layout.fillWidth: true }
        }
        OutputRow { box: page.parts.out_row; label: qsTr("auto_subs.save_as") }
    }

    RenderButton { page: root.page; text: qsTr("auto_subs.generate_subtitles_2"); iconName: "captions" }
    Flow {
        Layout.fillWidth: true
        spacing: Ui.s2
        visible: page.made
        Button { iconName: "flame"; text: qsTr("auto_subs.burn_into_the_video"); onClicked: page.burn() }
        Button { iconName: "paperclip"; text: qsTr("auto_subs.add_as_a_subtitle_track"); onClicked: page.mux() }
        Button { iconName: "pencil"; text: qsTr("auto_subs.edit_subtitles"); onClicked: page.edit() }
    }
    LogView { Layout.fillWidth: true; log: page.log; lines: 8 }
}
