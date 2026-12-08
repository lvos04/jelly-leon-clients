package org.jellyfin.mobile.app

// JLC-0009: Intro, Recap en Outro staan standaard op vragen; een opgeslagen keuze wint altijd.

import android.content.Context
import android.content.SharedPreferences
import io.kotest.core.spec.style.FunSpec
import io.kotest.matchers.shouldBe
import io.mockk.every
import io.mockk.mockk
import org.jellyfin.mobile.player.mediasegments.MediaSegmentAction
import org.jellyfin.mobile.player.mediasegments.toMediaSegmentActionsString
import org.jellyfin.mobile.utils.Constants
import org.jellyfin.sdk.model.api.MediaSegmentType

private fun voorkeuren(opgeslagen: String?): AppPreferences {
    val opslag = mockk<SharedPreferences> {
        every { getString(Constants.PREF_MEDIA_SEGMENT_ACTIONS, any()) } answers { opgeslagen ?: secondArg() }
    }
    val context = mockk<Context> {
        every { packageName } returns "test"
        every { getSharedPreferences(any(), any()) } returns opslag
    }
    return AppPreferences(context)
}

class MediaSegmentStandaardTests : FunSpec({
    test("standaard: Intro, Recap en Outro vragen, nooit automatisch overslaan") {
        DEFAULT_MEDIA_SEGMENT_ACTIONS shouldBe mapOf(
            MediaSegmentType.INTRO to MediaSegmentAction.ASK_TO_SKIP,
            MediaSegmentType.RECAP to MediaSegmentAction.ASK_TO_SKIP,
            MediaSegmentType.OUTRO to MediaSegmentAction.ASK_TO_SKIP,
        )
        voorkeuren(null).mediaSegmentActions shouldBe DEFAULT_MEDIA_SEGMENT_ACTIONS.toMediaSegmentActionsString()
    }

    test("opgeslagen keuze wint van de standaard en wordt niet aangevuld met Recap") {
        val eigen = mapOf(MediaSegmentType.INTRO to MediaSegmentAction.SKIP).toMediaSegmentActionsString()
        voorkeuren(eigen).mediaSegmentActions shouldBe eigen
    }
})
