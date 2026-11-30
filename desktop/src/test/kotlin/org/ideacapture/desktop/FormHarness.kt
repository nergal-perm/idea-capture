package org.ideacapture.desktop

import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import org.ideacapture.*
import org.junit.Test

class FormHarness {
    @get:org.junit.Rule val ui = createComposeRule()
    @Volatile private var exited = false
    @org.junit.Before fun requiresIsolatedCampaign() { org.junit.Assume.assumeTrue(System.getenv("TEST_FORM_CAMPAIGN") == "1") }
    private fun field(label: String) = ui.onNode(hasText(label) and hasSetTextAction())
    private fun enter(label: String, text: String) { field(label).performScrollTo().performTextInput(text) }
    private fun save() {
        ui.onNodeWithText("Save", useUnmergedTree = true).performClick()
        try {
            ui.waitUntil(10000) { exited || ui.onAllNodesWithText("Saved on this device").fetchSemanticsNodes().isNotEmpty() }
        } catch (failure: Throwable) {
            System.err.println(ui.onRoot().printToString())
            throw failure
        }
    }
    @Test fun dismissedDraftResumesAndIncomingSourceNeedsExplicitReplacement() {
        val entries = kotlinx.coroutines.channels.Channel<UiEntry>(kotlinx.coroutines.channels.Channel.UNLIMITED)
        ui.setContent { CaptureApp(true, receivedSource(), onExit = { exited = true }, entries = entries) }
        enter("Your own comment", "Retained thought Ω")
        category("idea")
        ui.onNodeWithText("Dismiss").performClick()
        ui.runOnIdle { entries.trySend(UiEntry(capture = true)) }
        field("Your own comment").assertTextContains("Retained thought Ω")
        ui.onNodeWithText("Category: idea").performScrollTo().assertExists()
        ui.runOnIdle { entries.trySend(UiEntry(capture = true, source = SourceMaterial("Incoming second source"))) }
        ui.waitUntil(5000) { ui.onAllNodesWithText("Replace unsaved draft?").fetchSemanticsNodes().isNotEmpty() }
        ui.onNodeWithText("Return to existing draft").performClick()
        field("Source material").assertTextContains("  Immutable received source Ω\n  ")
        field("Your own comment").assertTextContains("Retained thought Ω")
        ui.runOnIdle { entries.trySend(UiEntry(capture = true, source = SourceMaterial("Incoming second source"))) }
        ui.waitUntil(5000) { ui.onAllNodesWithText("Discard draft and replace").fetchSemanticsNodes().isNotEmpty() }
        ui.onNodeWithText("Discard draft and replace").performClick()
        field("Source material").assertTextContains("Incoming second source")
        field("Your own comment").assertTextEquals("", "Your own comment")
        ui.onNodeWithText("Category: none").performScrollTo().assertExists()
        exited = false
        save()
    }
    @Test fun factoryCaptureClosesFormBeforeTitleIsReady() {
        val directory = System.getenv("TEST_FACTORY_TICKETS")
        org.junit.Assume.assumeTrue(directory != null)
        val comment = "  Идея о пересмотре решения\nвторая строка  "
        ui.setContent { CaptureApp(true, onExit = { exited = true }) }
        enter("Your own comment", comment)
        ui.onNodeWithText("Отправить в Фабрику").performClick()
        ui.waitUntil(4000) { exited }
        val ticket = java.io.File(checkNotNull(directory)).listFiles()!!.single { it.extension == "md" }.readText()
        org.junit.Assert.assertTrue(ticket.contains("status: \"pending-title\""))
        org.junit.Assert.assertTrue(ticket.endsWith(comment))
    }

    @Test fun sourceOnlyCaptureTravelsThroughTheActualForm() {
        ui.setContent { CaptureApp(true, onExit = { exited = true }) }
        enter("Source material", "  Цитата 🐈\nnext line\n  ")
        save()
    }
    @Test fun chromiumAdapterSourceTravelsThroughTheActualForm() {
        val source = kotlinx.serialization.json.Json.decodeFromString<SourceMaterial>(System.`in`.readBytes().toString(Charsets.UTF_8))
        ui.setContent { CaptureApp(true, source, onExit = { exited = true }) }
        field("Source material").assertTextContains("  Привет Ω 😀\nLine two — café\n  ")
        ui.onNodeWithText("Title missing — optionally add it").performScrollTo().assertExists()
        if (System.getenv("TEST_CHROMIUM_COMMENT") == "1") {
            enter("Your own comment", "  Original Chromium thought Ω\n  ")
            enter("Title", "Author completed title")
            category("idea")
        }
        save()
    }
    @Test fun zoteroReaderSourceTravelsThroughTheActualForm() {
        val source = kotlinx.serialization.json.Json.decodeFromString<SourceMaterial>(System.`in`.readBytes().toString(Charsets.UTF_8))
        val pdf = System.getenv("TEST_ZOTERO_KIND") == "pdf"
        val expected = if (pdf) "Привет Ω 😀\nLine two — café" else "  Привет Ω 😀\nLine two — café\n  "
        check(source.text == expected) { "Actual reader selection differs from the independent literal fixture" }
        ui.setContent { CaptureApp(true, source, onExit = { exited = true }) }
        field("Source material").assertTextContains(expected)
        if (pdf) {
            field("Title").performScrollTo().assertTextContains("Synthetic bibliographic title Ω")
            enter("Your own comment", "  Original Zotero thought Ω\n  ")
            category("question")
        } else {
            ui.onNodeWithText("Title missing — optionally add it").performScrollTo().assertExists()
            ui.onNodeWithText("Link missing — optionally add it").performScrollTo().assertExists()
            enter("Title", "Author completed snapshot title")
            enter("Link", "https://example.invalid/manual-snapshot")
        }
        save()
    }
    @Test fun commentOnlyCaptureTravelsThroughTheActualForm() {
        ui.setContent { CaptureApp(true, onExit = { exited = true }) }
        enter("Your own comment", "  Моя мысль Ω 😀\n\nnext line\n  ")
        save()
    }
    @Test fun metadataAloneIsRejectedAndMissingContextCanBeCompletedWithoutLosingInput() {
        val source = SourceMaterial(context = SourceContext(title = ContextValue("", "received"), url = ContextValue("", "received"), application = ContextValue("Synthetic reader", "received"), filename = ContextValue("Exact source 🐈.pdf", "received")))
        ui.setContent { CaptureApp(true, source, onExit = { exited = true }) }
        ui.onNodeWithText("Title missing — optionally add it").performScrollTo().assertExists()
        ui.onNodeWithText("Link missing — optionally add it").performScrollTo().assertExists()
        ui.onNodeWithText("Save").performClick()
        ui.onNodeWithText("Enter source material, a valid source link or a comment").assertExists()
        enter("Title", "Manual title")
        ui.onNodeWithText("Save").performClick()
        ui.onNodeWithText("Enter source material, a valid source link or a comment").assertExists()
        enter("Link", "https://example.invalid/manual-only")
        ui.onNodeWithText("Title (manual)").performScrollTo().assertExists()
        save()
    }
    @Test fun receivedSourceAndManualCommentHaveOneOptionalCategoryForTheWholeCapture() {
        val source = SourceMaterial("  Received source café\n\n  ", SourceContext(
            ContextValue("Actual received title", "received"), ContextValue("https://example.invalid/received", "received"),
            ContextValue("Synthetic application", "received"), ContextValue("Original Ω.pdf", "received")))
        ui.setContent { CaptureApp(false, source, onExit = { exited = true }) }
        ui.onNodeWithText("New capture").performClick()
        enter("Your own comment", "  Original comment — separate\n  ")
        ui.onNodeWithText("Category: none").performScrollTo().performClick()
        ui.onNodeWithText("idea", useUnmergedTree = true).performClick()
        save()
        ui.waitUntil(10000) { ui.onAllNodesWithText("Delivery queue").fetchSemanticsNodes().isNotEmpty() }
        ui.waitUntil(10000) { ui.onAllNodesWithText("Actual received title").fetchSemanticsNodes().isNotEmpty() }
        ui.onNode(hasText("Source + comment", substring = true) and hasText("idea", substring = true)).assertExists()
        ui.onNodeWithText("  Original comment — separate\n  ").assertDoesNotExist()
    }
    private fun receivedSource() = SourceMaterial("  Immutable received source Ω\n  ", SourceContext(
        ContextValue("Received title", "received"), ContextValue("https://example.invalid/immutable", "received"),
        ContextValue("Received application", "received"), ContextValue("Original file.pdf", "received")))
    private fun category(value: String, current: String = "none") {
        ui.onNodeWithText("Category: $current").performScrollTo().performClick()
        ui.onNodeWithText(value, useUnmergedTree = true).performClick()
    }
    private fun signalAndAwaitRepair(name: String) {
        val control = java.nio.file.Path.of(System.getenv("TEST_FORM_CONTROL"))
        java.nio.file.Files.writeString(control.resolve(name), "observed")
        ui.waitUntil(20000) { java.nio.file.Files.exists(control.resolve("repaired")) }
    }
    @Test fun knownLocalFailurePreservesEditableSourceContextCommentAndCategory() {
        ui.setContent { CaptureApp(true, receivedSource(), onExit = { exited = true }) }
        enter("Your own comment", "  Original author comment\n  ")
        category("task")
        ui.onNodeWithText("Save").performClick()
        ui.waitUntil(12000) { ui.onAllNodes(hasText("retained and editable", substring = true)).fetchSemanticsNodes().isNotEmpty() }
        listOf("Source material", "Title", "Link", "Application", "Filename", "Your own comment").forEach { field(it).assertIsEnabled() }
        ui.onNodeWithText("Category: task").assertIsEnabled()
        signalAndAwaitRepair("editable-observed")
        field("Source material").performScrollTo().performTextReplacement("  Edited source Ω\n  ")
        field("Your own comment").performScrollTo().performTextReplacement("  Edited author comment\n  ")
        field("Title").performScrollTo().performTextReplacement("Manual edited title")
        field("Link").performScrollTo().performTextReplacement("https://example.invalid/edited")
        field("Application").performScrollTo().performTextReplacement("Manual application")
        field("Filename").performScrollTo().performTextReplacement("Manual filename.pdf")
        category("event", "task")
        save()
    }
    @Test fun ambiguousSaveRetainsTheEntireImmutableCapture() {
        val entries = kotlinx.coroutines.channels.Channel<UiEntry>(kotlinx.coroutines.channels.Channel.UNLIMITED)
        ui.setContent { CaptureApp(true, receivedSource(), onExit = { exited = true }, entries = entries) }
        enter("Your own comment", "  Immutable author comment\n  ")
        category("fact")
        java.nio.file.Files.writeString(java.nio.file.Path.of(System.getenv("TEST_FORM_CONTROL")).resolve("ready-to-save"), "ready")
        ui.onNodeWithText("Save").performClick()
        ui.onNodeWithText("Saving…").assertExists()
        ui.onNodeWithText("Dismiss").performClick()
        exited = false
        java.nio.file.Files.writeString(java.nio.file.Path.of(System.getenv("TEST_FORM_CONTROL")).resolve("dismissed-while-saving"), "observed")
        ui.waitUntil(15000) { ui.onAllNodes(hasText("Save outcome is unknown", substring = true)).fetchSemanticsNodes().isNotEmpty() }
        listOf("Source material", "Title", "Link", "Application", "Filename", "Your own comment").forEach { ui.onNodeWithText(it).assertIsNotEnabled() }
        ui.onNodeWithText("Category: fact").assertIsNotEnabled()
        ui.onNodeWithText("Dismiss").performClick()
        exited = false
        ui.runOnIdle { entries.trySend(UiEntry(capture = true)) }
        ui.runOnIdle { entries.trySend(UiEntry(capture = true, source = SourceMaterial("Must never overwrite unresolved Save"))) }
        ui.waitUntil(5000) { ui.onAllNodesWithText("Replace unsaved draft?").fetchSemanticsNodes().isNotEmpty() }
        ui.onNodeWithText("Discard draft and replace").assertIsNotEnabled()
        ui.onNodeWithText("Return to existing draft").performClick()
        ui.onNodeWithText("Category: fact").assertIsNotEnabled()
        signalAndAwaitRepair("immutable-observed")
        ui.onNodeWithText("Retry save").performClick()
        ui.waitUntil(10000) { exited || ui.onAllNodesWithText("Saved on this device").fetchSemanticsNodes().isNotEmpty() }
    }
    @Test fun queueHasAnIdentifyingSourceLabelWhenReceivedTitleIsBlank() {
        val source = SourceMaterial("  Queue source with missing title\n  ", SourceContext(title = ContextValue(" ", "received")))
        ui.setContent { CaptureApp(false, source, onExit = { exited = true }) }
        ui.onNodeWithText("New capture").performClick()
        ui.onNodeWithText("Save").performClick()
        ui.waitUntil(10000) { ui.onAllNodes(hasText("Queue source with missing title", substring = true)).fetchSemanticsNodes().isNotEmpty() && ui.onAllNodesWithText("Delivery queue").fetchSemanticsNodes().isNotEmpty() }
    }
    @Test fun queueResolutionUsesTheActualService() {
        ui.setContent { CaptureApp(false, onExit = { exited = true }) }
        val label = if(System.getenv("TEST_QUEUE_ACTION") == "confirm_prior_delivery") "Confirm prior delivery" else "Authorize another publication"
        ui.waitUntil(12000) { ui.onAllNodesWithText(label, useUnmergedTree = true).fetchSemanticsNodes().isNotEmpty() }
        ui.onNode(hasText("Publication could not be established", substring = true)).assertExists()
        ui.onNodeWithText(label, useUnmergedTree = true).performScrollTo().performClick()
        ui.waitUntil(20000) { ui.onAllNodesWithText("No pending captures").fetchSemanticsNodes().isNotEmpty() }
    }
    @Test fun queueRetryUsesTheActualServiceAfterRepair() {
        ui.setContent { CaptureApp(false, onExit = { exited = true }) }
        ui.waitUntil(12000) { ui.onAllNodesWithText("Retry", useUnmergedTree = true).fetchSemanticsNodes().isNotEmpty() }
        ui.onNode(hasText("Source + comment", substring = true) and hasText("fact", substring = true)).assertExists()
        ui.onNode(hasText("Repair required:", substring = true)).assertExists()
        ui.onNodeWithText("Waiting for repair and Retry").assertExists()
        val control = java.nio.file.Path.of(System.getenv("TEST_FORM_CONTROL"))
        java.nio.file.Files.writeString(control.resolve("queue-observed"), "observed")
        ui.waitUntil(20000) { java.nio.file.Files.exists(control.resolve("repaired")) }
        ui.onNodeWithText("Retry", useUnmergedTree = true).performScrollTo().performClick()
        java.nio.file.Files.writeString(control.resolve("retry-clicked"), "clicked")
        ui.waitUntil(20000) { ui.onAllNodesWithText("No pending captures").fetchSemanticsNodes().isNotEmpty() }
    }
    @Test fun eachCategoryIsOptionalAndEditableBeforeSave() {
        val category = System.getenv("TEST_CATEGORY") ?: return
        ui.setContent { CaptureApp(true, onExit = { exited = true }) }
        enter("Source material", "  Source for category $category\n  ")
        enter("Your own comment", "  Comment for category $category\n  ")
        ui.onNodeWithText("Category: none").performScrollTo().performClick()
        ui.onNodeWithText("question", useUnmergedTree = true).performClick()
        ui.onNodeWithText("Category: question").performClick()
        ui.onNodeWithText(if (category == "none") "No category" else category, useUnmergedTree = true).performClick()
        save()
    }
}

fun main(args: Array<String>) {
    val result = org.junit.runner.JUnitCore().run(org.junit.runner.Request.method(FormHarness::class.java, args.single()))
    result.failures.forEach { System.err.println(it.trace) }
    check(result.wasSuccessful()) { "Actual form campaign failed" }
}
