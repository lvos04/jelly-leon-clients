package org.jellyfin.androidtv.ui.playback.overlay

// JLC-0008: overlay-tekst per segmenttype; andere talen en onbekende typen houden de upstream-tekst.

import io.kotest.core.spec.style.FunSpec
import io.kotest.matchers.shouldBe
import org.jellyfin.androidtv.R
import org.jellyfin.sdk.model.api.MediaSegmentType

class SkipOverlayTekstTests : FunSpec({
	test("Nederlands en Engels: een eigen tekst per type") {
		for (taal in listOf("nl", "en")) {
			skipOverlayTekst(MediaSegmentType.INTRO, taal) shouldBe R.string.jellyleon_skip_intro
			skipOverlayTekst(MediaSegmentType.RECAP, taal) shouldBe R.string.jellyleon_skip_recap
			skipOverlayTekst(MediaSegmentType.OUTRO, taal) shouldBe R.string.jellyleon_skip_outro
			skipOverlayTekst(MediaSegmentType.PREVIEW, taal) shouldBe R.string.jellyleon_skip_preview
			skipOverlayTekst(MediaSegmentType.COMMERCIAL, taal) shouldBe R.string.jellyleon_skip_commercial
		}
	}

	test("onbekend type, geen type en andere talen: upstream-tekst") {
		skipOverlayTekst(MediaSegmentType.UNKNOWN, "nl") shouldBe R.string.segment_action_skip
		skipOverlayTekst(null, "nl") shouldBe R.string.segment_action_skip
		skipOverlayTekst(MediaSegmentType.INTRO, "de") shouldBe R.string.segment_action_skip
	}
})
