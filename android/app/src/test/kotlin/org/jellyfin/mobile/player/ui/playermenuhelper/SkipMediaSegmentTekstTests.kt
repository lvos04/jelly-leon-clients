package org.jellyfin.mobile.player.ui.playermenuhelper

// JLC-0009: knoptekst per segmenttype; andere talen en onbekende typen houden de upstream-tekst.

import io.kotest.core.spec.style.FunSpec
import io.kotest.matchers.shouldBe
import org.jellyfin.mobile.R
import org.jellyfin.sdk.model.api.MediaSegmentType

class SkipMediaSegmentTekstTests : FunSpec({
    test("Nederlands en Engels: een eigen tekst per type") {
        for (taal in listOf("nl", "en")) {
            skipMediaSegmentTekst(MediaSegmentType.INTRO, taal) shouldBe R.string.jellyleon_skip_intro
            skipMediaSegmentTekst(MediaSegmentType.RECAP, taal) shouldBe R.string.jellyleon_skip_recap
            skipMediaSegmentTekst(MediaSegmentType.OUTRO, taal) shouldBe R.string.jellyleon_skip_outro
            skipMediaSegmentTekst(MediaSegmentType.PREVIEW, taal) shouldBe R.string.jellyleon_skip_preview
            skipMediaSegmentTekst(MediaSegmentType.COMMERCIAL, taal) shouldBe R.string.jellyleon_skip_commercial
        }
    }

    test("onbekend type, geen type en andere talen: upstream-tekst") {
        skipMediaSegmentTekst(MediaSegmentType.UNKNOWN, "nl") shouldBe R.string.skip_media_segment
        skipMediaSegmentTekst(null, "nl") shouldBe R.string.skip_media_segment
        skipMediaSegmentTekst(MediaSegmentType.INTRO, "de") shouldBe R.string.skip_media_segment
    }
})
