package org.jellyfin.androidtv.ui.playback.segment

// JLC-0008: Intro, Recap en Outro staan standaard op vragen; een opgeslagen keuze wint altijd.

import io.kotest.core.spec.style.FunSpec
import io.kotest.matchers.shouldBe
import io.mockk.every
import io.mockk.mockk
import org.jellyfin.androidtv.preference.UserPreferences
import org.jellyfin.sdk.api.client.ApiClient
import org.jellyfin.sdk.model.api.MediaSegmentType

private fun opslag(waarde: String) = mockk<UserPreferences> {
	every { this@mockk[UserPreferences.mediaSegmentActions] } returns waarde
}

private fun repo(waarde: String) = MediaSegmentRepositoryImpl(opslag(waarde), mockk<ApiClient>())

class MediaSegmentStandaardTests : FunSpec({
	val standaard = UserPreferences.mediaSegmentActions.defaultValue

	test("standaard: Intro, Recap en Outro vragen, nooit automatisch overslaan") {
		val r = repo(standaard)
		for (type in listOf(MediaSegmentType.INTRO, MediaSegmentType.RECAP, MediaSegmentType.OUTRO)) {
			r.getDefaultSegmentTypeAction(type) shouldBe MediaSegmentAction.ASK_TO_SKIP
		}
		MediaSegmentType.entries.none {
			r.getDefaultSegmentTypeAction(it) == MediaSegmentAction.SKIP
		} shouldBe true
	}

	test("opgeslagen keuze wint van de standaard") {
		val r = repo(
			mapOf(
				MediaSegmentType.INTRO to MediaSegmentAction.SKIP,
				MediaSegmentType.RECAP to MediaSegmentAction.NOTHING,
			).toMediaSegmentActionsString()
		)
		r.getDefaultSegmentTypeAction(MediaSegmentType.INTRO) shouldBe MediaSegmentAction.SKIP
		r.getDefaultSegmentTypeAction(MediaSegmentType.RECAP) shouldBe MediaSegmentAction.NOTHING
		// Een eerder opgeslagen map zonder Recap wordt niet aangevuld met de nieuwe standaard.
		repo(mapOf(MediaSegmentType.INTRO to MediaSegmentAction.ASK_TO_SKIP).toMediaSegmentActionsString())
			.getDefaultSegmentTypeAction(MediaSegmentType.RECAP) shouldBe MediaSegmentAction.NOTHING
	}
})
