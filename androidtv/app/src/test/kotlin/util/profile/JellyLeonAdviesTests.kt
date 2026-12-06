package org.jellyfin.androidtv.util.profile

// JLC-0007: alleen beperkende adviesregels; het rapport eenmaal per appversie en zonder apparaatgegevens.

import io.kotest.core.spec.style.FunSpec
import io.kotest.matchers.collections.shouldBeEmpty
import io.kotest.matchers.collections.shouldContain
import io.kotest.matchers.collections.shouldNotContain
import io.kotest.matchers.shouldBe
import io.kotest.matchers.shouldNotBe
import io.kotest.matchers.types.shouldBeSameInstanceAs
import io.mockk.mockk
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.jellyfin.sdk.model.api.CodecType
import org.jellyfin.sdk.model.api.DeviceProfile
import org.jellyfin.sdk.model.api.ProfileConditionValue

private fun basisProfiel(): DeviceProfile = createDeviceProfile(
	mediaTest = mockk<MediaCodecCapabilitiesTest>(relaxed = true),
	maxBitrate = 20_000_000,
	isAC3Enabled = true,
	downMixAudio = false,
	assDirectPlay = false,
	pgsDirectPlay = true,
	jellyfinTenEleven = true,
)

private fun advies(regels: String, actief: Boolean = true, opties: String = "{}") = Json.parseToJsonElement(
	"""{"device_id":"x","advice_version":"1","advice_active":$actief,"role":"jelly_leon_app","rules":[$regels],
	"options":$opties,"probe_requested":false,"server_correction":null}"""
).jsonObject

private fun regel(kind: String, effect: String, scope: String = "{}", state: String = "actief") =
	"""{"id":"r","kind":"$kind","state":"$state","scope":$scope,"effect":$effect}"""

private fun samengevoegd(a: JsonObject) = JellyLeonAdvies.voegSamen(basisProfiel(), JellyLeonAdvies.beperkendeRegels(a))

class JellyLeonAdviesTests : FunSpec({
	test("verruimend advies verandert het profiel niet") {
		val verruimend = listOf(
			regel("enable", """{"direct_play":"allow"}"""),
			regel("enable", """{"options":{"supportsDolbyVision":true}}"""),
			regel("restrict", """{"direct_play":"allow"}"""),
			regel("restrict", """{"options":{"supportsHdr10":true}}"""),
			regel("restrict", """{"options":{"maxAudioChannels":0}}"""),
			regel("restrict", """{"options":{"onbekend":false}}"""),
			regel("restrict", """{"direct_play":"deny","extra":1}"""),
			regel("restrict", """{}"""),
			regel("restrict", """{"direct_play":"deny"}""", state = "voorgesteld"),
		)
		for (r in verruimend) {
			JellyLeonAdvies.beperkendeRegels(advies(r)).shouldBeEmpty()
			samengevoegd(advies(r)) shouldBe basisProfiel()
		}
		// Het samengevoegde top-level options wordt nooit gelezen.
		samengevoegd(advies("", opties = """{"supportsDolbyVision":true,"maxAudioChannels":8}""")) shouldBe basisProfiel()
	}

	test("advies uit of zonder regels geeft exact het upstreamprofiel") {
		val p = basisProfiel()
		JellyLeonAdvies.voegSamen(p, emptyList()) shouldBeSameInstanceAs p
		JellyLeonAdvies.beperkendeRegels(advies(regel("restrict", """{"direct_play":"deny"}"""), actief = false)).shouldBeEmpty()
	}

	test("een beperkende regel wordt toegepast") {
		val p = samengevoegd(advies(regel("restrict", """{"direct_play":"deny"}""", """{"container":"mkv","video_codec":"hevc"}""")))
		p shouldNotBe basisProfiel()
		val nieuw = p.codecProfiles.last()
		nieuw.type shouldBe CodecType.VIDEO
		nieuw.codec shouldBe "hevc"
		nieuw.container shouldBe "mkv"
		nieuw.conditions.single().property shouldBe ProfileConditionValue.WIDTH
		nieuw.conditions.single().isRequired shouldBe true
		p.codecProfiles.size shouldBe basisProfiel().codecProfiles.size + 1
	}

	test("supportsDts false haalt dts weg zonder een lege codeclijst achter te laten") {
		val p = samengevoegd(advies(regel("restrict", """{"options":{"supportsDts":false,"maxAudioChannels":2}}""")))
		for (d in p.directPlayProfiles) {
			val codecs = d.audioCodec?.split(',').orEmpty()
			codecs shouldNotContain "dts"
			codecs shouldNotContain "dca"
			d.audioCodec shouldNotBe ""
		}
		p.transcodingProfiles.forEach { it.audioCodec.split(',') shouldNotContain "dts" }
		p.codecProfiles.flatMap { it.conditions }.map { it.property } shouldContain ProfileConditionValue.AUDIO_CHANNELS
	}

	test("HDR uit voegt alleen een voorwaarde toe") {
		val p = samengevoegd(advies(regel("restrict", """{"options":{"supportsHdr10":false}}""")))
		p.codecProfiles.last().conditions.single().property shouldBe ProfileConditionValue.VIDEO_RANGE_TYPE
		p.directPlayProfiles shouldBe basisProfiel().directPlayProfiles
	}

	test("het rapport gaat eenmaal per appversie en nooit met de opt-out aan") {
		JellyLeonAdvies.moetRapportSturen(true, "", "1.0", true) shouldBe true
		JellyLeonAdvies.moetRapportSturen(true, "1.0", "1.0", true) shouldBe false
		JellyLeonAdvies.moetRapportSturen(true, "1.0", "1.1", true) shouldBe true
		JellyLeonAdvies.moetRapportSturen(false, "", "1.0", true) shouldBe false
		JellyLeonAdvies.moetRapportSturen(true, "", "1.0", false) shouldBe false
	}

	test("het rapport bevat alleen schemavelden en geen apparaatgegevens") {
		val r = JellyLeonAdvies.maakRapport(mapOf("video/hevc;dv" to true, "video/avc" to false), true, "2026-12-06T00:00:00Z")
		r.keys shouldBe setOf("suite_version", "client", "results", "display", "measured_at")
		r["client"]!!.jsonObject.keys shouldBe setOf("name", "version", "role", "layout")
		val tekst = r.toString()
		for (verboden in listOf("model", "brand", "manufacturer", "soc", "package", "serial")) {
			tekst.lowercase().contains("\"$verboden") shouldBe false
		}
		tekst.contains("dvh1") shouldBe true
	}

	test("een voorwaarde die upstream ConditionProcessor niet aankan wordt geweigerd") {
		fun cc(conditie: String, eigenschap: String, waarde: String) =
			regel("restrict", """{"codec_conditions":[{"Condition":"$conditie","Property":"$eigenschap","Value":"$waarde"}]}""")
		val ongeldig = listOf(
			cc("LessThanEqual", "VideoRangeType", "SDR"), cc("GreaterThanEqual", "VideoRangeType", "SDR"),
			cc("LessThanEqual", "VideoProfile", "main"), cc("GreaterThanEqual", "AudioProfile", "lc"),
			cc("LessThanEqual", "IsAnamorphic", "true"), cc("EqualsAny", "IsInterlaced", "true"),
			cc("LessThanEqual", "VideoTimestamp", "None"), cc("EqualsAny", "VideoTimestamp", "None"),
			cc("Equals", "VideoCodec", "hevc"),
		)
		for (r in ongeldig) {
			JellyLeonAdvies.beperkendeRegels(advies(r)).shouldBeEmpty()
			samengevoegd(advies(r)) shouldBe basisProfiel()
		}
		val geldig = listOf(
			cc("LessThanEqual", "Width", "1920"), cc("GreaterThanEqual", "VideoBitDepth", "8"), cc("EqualsAny", "AudioChannels", "2|6"),
			cc("NotEquals", "VideoRangeType", "DOVI"), cc("EqualsAny", "VideoProfile", "main|high"), cc("Equals", "IsAvc", "true"),
		)
		for (r in geldig) JellyLeonAdvies.beperkendeRegels(advies(r)).size shouldBe 1
	}
})
