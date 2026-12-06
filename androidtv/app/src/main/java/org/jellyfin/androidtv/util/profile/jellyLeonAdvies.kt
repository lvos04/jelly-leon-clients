package org.jellyfin.androidtv.util.profile

// JLC-0007 (B03-069, Android TV): het capabilityrapport automatisch naar Jelly Leon sturen (E2) en alleen beperkende
// regels uit het profieladvies (E1) in het apparaatprofiel samenvoegen. Fork-eigen bestand.

import android.content.Context
import android.os.Build
import androidx.core.content.ContextCompat
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.put
import org.jellyfin.androidtv.BuildConfig
import org.jellyfin.preference.booleanPreference
import org.jellyfin.preference.store.SharedPreferenceStore
import org.jellyfin.preference.stringPreference
import org.jellyfin.sdk.api.client.ApiClient
import org.jellyfin.sdk.api.client.util.AuthorizationHeaderBuilder
import org.jellyfin.sdk.model.api.CodecProfile
import org.jellyfin.sdk.model.api.CodecType
import org.jellyfin.sdk.model.api.DeviceProfile
import org.jellyfin.sdk.model.api.ProfileCondition
import org.jellyfin.sdk.model.api.ProfileConditionType
import org.jellyfin.sdk.model.api.ProfileConditionValue
import org.jellyfin.sdk.model.api.SubtitleDeliveryMethod
import timber.log.Timber
import kotlinx.coroutines.CancellationException
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.time.Instant
import java.util.UUID

/** De opt-out (BG-30: standaard automatisch sturen) en de laatst gestuurde appversie. Eigen bestand, los van upstream. */
class JellyLeonVoorkeuren(context: Context) : SharedPreferenceStore(
	sharedPreferences = context.getSharedPreferences(NAAM, Context.MODE_PRIVATE)
) {
	companion object {
		const val NAAM = "jellyleon_probe"

		val automatischRapport = booleanPreference("automatisch_rapport", true)
		val gestuurdeVersie = stringPreference("gestuurde_versie", "")
	}
}

object JellyLeonAdvies {
	const val ROL = "jelly_leon_app"
	const val SUITE = "jlc-androidtv-1"
	private const val ADVIES = "/media/v1/devices/self/advice"
	private const val PROBE = "/media/v1/devices/self/probe"
	private const val TIJDSLIMIET_MS = 8_000
	private const val MAX_ANTWOORD = 256 * 1024

	private val json = Json { ignoreUnknownKeys = true }

	/** De beperkende regels van de huidige sessie; leeg = exact het upstreamprofiel. */
	@Volatile
	var regels: List<JsonObject> = emptyList()
		private set

	/** Eenmaal per appversie, nooit met de opt-out aan en alleen als de server om een rapport vraagt. */
	fun moetRapportSturen(automatisch: Boolean, gestuurdeVersie: String, versie: String, gevraagd: Boolean) =
		automatisch && gestuurdeVersie != versie && gevraagd

	/**
	 * Bij elke sessiestart: één keer advies ophalen, zo nodig één rapport sturen en daarna het advies opnieuw lezen.
	 * Een server zonder module (404/501), geen netwerk of een time-out laat het profiel upstream; er is geen herhaling.
	 */
	fun bijSessieStart(context: Context, api: ApiClient) {
		regels = emptyList()
		val basis = api.baseUrl ?: return
		val token = api.accessToken ?: return
		val auth = AuthorizationHeaderBuilder.buildHeader(
			clientName = api.clientInfo.name,
			clientVersion = api.clientInfo.version,
			deviceId = api.deviceInfo.id,
			deviceName = api.deviceInfo.name,
			accessToken = token,
		)
		try {
			var advies = haalAdvies(basis, auth) ?: return
			val voorkeuren = JellyLeonVoorkeuren(context)
			val gevraagd = (advies["probe_requested"] as? JsonPrimitive)?.booleanOrNull == true
			if (moetRapportSturen(
					voorkeuren[JellyLeonVoorkeuren.automatischRapport],
					voorkeuren[JellyLeonVoorkeuren.gestuurdeVersie],
					BuildConfig.VERSION_NAME,
					gevraagd,
				)
			) {
				// Eerst vastleggen: ook een mislukte poging telt, zodat er nooit een lus ontstaat.
				voorkeuren[JellyLeonVoorkeuren.gestuurdeVersie] = BuildConfig.VERSION_NAME
				val status = verzoek("PUT", basis.trimEnd('/') + PROBE, auth, maakRapport(context).toString())
				Timber.i("JLC-PROBE status=%d", status.first)
				if (status.first == HttpURLConnection.HTTP_ACCEPTED) advies = haalAdvies(basis, auth) ?: return
			} else {
				Timber.i("JLC-PROBE overgeslagen gevraagd=%b", gevraagd)
			}
			val beperkend = beperkendeRegels(advies)
			regels = beperkend
			val alle = (advies["rules"] as? JsonArray)?.size ?: 0
			Timber.i("JLC-ADVIES regels=%d beperkend=%d genegeerd=%d", alle, beperkend.size, alle - beperkend.size)
		} catch (fout: Exception) {
			// Elke fout (netwerk, MediaCodec, onverwachte RuntimeException) laat het upstreamprofiel gelden; annulering niet.
			if (fout is CancellationException) throw fout
			Timber.i("JLC-ADVIES niet bereikbaar (%s): upstreamprofiel", fout.javaClass.simpleName)
		}
	}

	private fun haalAdvies(basis: String, auth: String): JsonObject? {
		val query = "?role=$ROL&client_version=" + URLEncoder.encode(BuildConfig.VERSION_NAME, "UTF-8")
		val (status, tekst) = verzoek("GET", basis.trimEnd('/') + ADVIES + query, auth, null)
		if (status != HttpURLConnection.HTTP_OK || tekst == null) {
			Timber.i("JLC-ADVIES status=%d: upstreamprofiel", status)
			return null
		}
		return runCatching { json.parseToJsonElement(tekst).jsonObject }.getOrNull()
	}

	private fun verzoek(methode: String, url: String, auth: String, body: String?): Pair<Int, String?> {
		val verbinding = URL(url).openConnection() as HttpURLConnection
		try {
			verbinding.requestMethod = methode
			verbinding.connectTimeout = TIJDSLIMIET_MS
			verbinding.readTimeout = TIJDSLIMIET_MS
			verbinding.instanceFollowRedirects = false
			verbinding.setRequestProperty("Authorization", auth)
			verbinding.setRequestProperty("Accept", "application/json")
			if (body != null) {
				verbinding.doOutput = true
				verbinding.setRequestProperty("Content-Type", "application/json")
				verbinding.setRequestProperty("Idempotency-Key", UUID.randomUUID().toString())
				verbinding.outputStream.use { it.write(body.toByteArray()) }
			}
			val status = verbinding.responseCode
			if (status != HttpURLConnection.HTTP_OK) return status to null
			val bytes = verbinding.inputStream.use { it.readNBytesCompat(MAX_ANTWOORD + 1) }
			return status to if (bytes.size > MAX_ANTWOORD) null else bytes.decodeToString()
		} finally {
			verbinding.disconnect()
		}
	}

	private fun java.io.InputStream.readNBytesCompat(max: Int): ByteArray {
		val uit = java.io.ByteArrayOutputStream()
		val buffer = ByteArray(8192)
		while (uit.size() < max) {
			val n = read(buffer, 0, minOf(buffer.size, max - uit.size()))
			if (n < 0) break
			uit.write(buffer, 0, n)
		}
		return uit.toByteArray()
	}

	/**
	 * Het proberapport (F5.5.2 `ProbeReport`) uit dezelfde bronnen als `createDeviceProfileReport` (MediaCodecList en
	 * de HDR-vlag van het scherm): geen merk, model, SoC, schermnaam of pakketnaam.
	 */
	fun maakRapport(context: Context): JsonObject {
		val test = MediaCodecCapabilitiesTest(context)
		val hdrScherm = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
			ContextCompat.getDisplayOrDefault(context).isHdr
		} else null
		return maakRapport(
			mapOf(
				"video/avc" to test.supportsAVC(),
				"video/hevc" to test.supportsHevc(),
				"video/hevc;hdr10" to test.supportsHevcHDR10(),
				"video/hevc;hdr10plus" to test.supportsHevcHDR10Plus(),
				"video/hevc;dv" to test.supportsHevcDolbyVision(),
				"video/av01" to test.supportsAV1(),
				"video/av01;hdr10" to test.supportsAV1HDR10(),
				"video/av01;hdr10plus" to test.supportsAV1HDR10Plus(),
				"video/wvc1" to test.supportsVc1(),
			),
			hdrScherm,
			Instant.now().toString(),
		)
	}

	/** Puur deel van het rapport (testbaar zonder apparaat). */
	fun maakRapport(steun: Map<String, Boolean>, hdrScherm: Boolean?, gemeten: String) = buildJsonObject {
		put("suite_version", SUITE)
		put("client", buildJsonObject {
			put("name", "Jellyfin Android TV")
			put("version", BuildConfig.VERSION_NAME)
			put("role", ROL)
			put("layout", "tv")
		})
		put("results", buildJsonArray {
			for ((sleutel, ok) in steun) {
				val (mime, hdr) = sleutel.split(';').let { it[0] to it.getOrNull(1) }
				add(buildJsonObject {
					put("config", buildJsonObject {
						put("type", "media-source")
						put("content_type", if (hdr == "dv") "video/mp4; codecs=\"dvh1\"" else mime)
						if (hdr != null) put("transfer_function", "pq")
						when (hdr) {
							"hdr10" -> put("hdr_metadata_type", "smpteSt2086")
							"hdr10plus" -> put("hdr_metadata_type", "smpteSt2094-40")
						}
					})
					put("supported", ok)
					put("method", "MediaCodecList")
				})
			}
		})
		if (hdrScherm != null) put("display", buildJsonObject { put("dynamic_range_high", hdrScherm) })
		put("measured_at", gemeten)
	}

	private val leveringStaten = setOf("actief", "bevestigd")
	private val boolOpties = setOf("supportsHdr10", "supportsHlg", "supportsDolbyVision", "supportsDts", "supportsTrueHd", "enablePgsRender")
	private val effectVelden = setOf("direct_play", "prefer", "options", "codec_conditions")

	/**
	 * Alleen regels die niets verruimen: soort `restrict`, geleverd (actief of bevestigd) en een effect zonder `allow`,
	 * zonder optie die aan gaat en zonder onbekend veld. Advies uit (`advice_active` niet waar) = geen regels.
	 * Het samengevoegde veld `options` van het advies wordt nooit gelezen: daar kunnen verruimende opties in staan.
	 */
	fun beperkendeRegels(advies: JsonObject): List<JsonObject> {
		if ((advies["advice_active"] as? JsonPrimitive)?.booleanOrNull != true) return emptyList()
		return (advies["rules"] as? JsonArray).orEmpty().mapNotNull { it as? JsonObject }.filter { regel ->
			tekst(regel["kind"]) == "restrict" && tekst(regel["state"]) in leveringStaten &&
				(regel["effect"] as? JsonObject)?.let(::isBeperkend) == true
		}
	}

	fun isBeperkend(effect: JsonObject): Boolean {
		if (effect.isEmpty() || !effectVelden.containsAll(effect.keys)) return false
		effect["direct_play"]?.let { if (tekst(it) != "deny") return false }
		effect["prefer"]?.let { if (it !is JsonPrimitive || !it.isString) return false }
		effect["options"]?.let { opties ->
			if (opties !is JsonObject) return false
			for ((naam, waarde) in opties) {
				val ok = when (naam) {
					"maxAudioChannels" -> (waarde as? JsonPrimitive)?.intOrNull?.let { it in 1..16 } == true
					in boolOpties -> (waarde as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == false
					else -> false
				}
				if (!ok) return false
			}
		}
		effect["codec_conditions"]?.let { lijst ->
			if (lijst !is JsonArray || lijst.any { voorwaarde(it) == null }) return false
		}
		return true
	}

	private fun tekst(e: JsonElement?) = (e as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

	private val audioEigenschappen = setOf(
		ProfileConditionValue.AUDIO_CHANNELS, ProfileConditionValue.AUDIO_BITRATE, ProfileConditionValue.AUDIO_PROFILE,
		ProfileConditionValue.AUDIO_SAMPLE_RATE, ProfileConditionValue.AUDIO_BIT_DEPTH, ProfileConditionValue.IS_SECONDARY_AUDIO,
	)

	// Per eigenschap de voorwaarden die upstream `ConditionProcessor` aankan; een andere combinatie gooit daar een
	// uitzondering (PlaybackInfo faalt dan voor elk item in de scope), dus zo'n voorwaarde wordt geweigerd.
	private val getalVoorwaarden = setOf(
		ProfileConditionType.EQUALS, ProfileConditionType.NOT_EQUALS, ProfileConditionType.LESS_THAN_EQUAL,
		ProfileConditionType.GREATER_THAN_EQUAL, ProfileConditionType.EQUALS_ANY,
	)
	private val tekstVoorwaarden = setOf(ProfileConditionType.EQUALS, ProfileConditionType.NOT_EQUALS, ProfileConditionType.EQUALS_ANY)
	private val boolVoorwaarden = setOf(ProfileConditionType.EQUALS, ProfileConditionType.NOT_EQUALS)
	private val toegestaneVoorwaarden: Map<ProfileConditionValue, Set<ProfileConditionType>> = buildMap {
		listOf(
			ProfileConditionValue.WIDTH, ProfileConditionValue.HEIGHT, ProfileConditionValue.VIDEO_BIT_DEPTH,
			ProfileConditionValue.VIDEO_BITRATE, ProfileConditionValue.VIDEO_FRAMERATE, ProfileConditionValue.VIDEO_LEVEL,
			ProfileConditionValue.PACKET_LENGTH, ProfileConditionValue.REF_FRAMES,
			ProfileConditionValue.NUM_AUDIO_STREAMS, ProfileConditionValue.NUM_VIDEO_STREAMS,
			ProfileConditionValue.AUDIO_CHANNELS, ProfileConditionValue.AUDIO_BITRATE, ProfileConditionValue.AUDIO_SAMPLE_RATE,
			ProfileConditionValue.AUDIO_BIT_DEPTH,
		).forEach { put(it, getalVoorwaarden) }
		listOf(
			ProfileConditionValue.VIDEO_PROFILE, ProfileConditionValue.VIDEO_RANGE_TYPE, ProfileConditionValue.VIDEO_CODEC_TAG,
			ProfileConditionValue.AUDIO_PROFILE,
		).forEach { put(it, tekstVoorwaarden) }
		listOf(
			ProfileConditionValue.IS_ANAMORPHIC, ProfileConditionValue.IS_INTERLACED, ProfileConditionValue.IS_AVC,
			ProfileConditionValue.IS_SECONDARY_AUDIO, ProfileConditionValue.VIDEO_TIMESTAMP,
		).forEach { put(it, boolVoorwaarden) }
	}

	private fun voorwaarde(e: JsonElement): ProfileCondition? {
		val o = e as? JsonObject ?: return null
		val soort = ProfileConditionType.entries.firstOrNull { it.serialName == tekst(o["Condition"]) } ?: return null
		val eigenschap = ProfileConditionValue.entries.firstOrNull { it.serialName == tekst(o["Property"]) } ?: return null
		if (soort !in toegestaneVoorwaarden[eigenschap].orEmpty()) return null
		val waarde = tekst(o["Value"]) ?: return null
		return ProfileCondition(soort, eigenschap, waarde, false)
	}

	// Ondertitel- en Dolby Vision-profiel kan een apparaatprofiel niet uitdrukken; zo'n scopeveld maakt de beperking breder.
	private val hdr10Bereiken = listOf("HDR10", "HDR10Plus", "DOVIWithHDR10", "DOVIWithHDR10Plus", "DOVIWithELHDR10Plus")
	private val hlgBereiken = listOf("HLG", "DOVIWithHLG")
	private val dvBereiken = listOf("DOVI", "DOVIWithEL")

	/**
	 * Voegt de beperkende regels toe aan het upstreamprofiel. Elke stap haalt alleen iets weg of voegt een voorwaarde
	 * toe die moet gelden; zonder regels komt exact hetzelfde profiel terug.
	 */
	fun voegSamen(profiel: DeviceProfile, regels: List<JsonObject> = this.regels): DeviceProfile {
		val toegestaan = regels.filter { tekst(it["kind"]) == "restrict" && (it["effect"] as? JsonObject)?.let(::isBeperkend) == true }
		if (toegestaan.isEmpty()) return profiel
		var p = profiel
		val extra = mutableListOf<CodecProfile>()
		val weg = mutableSetOf<String>()
		var geenPgsIngebed = false
		for (regel in toegestaan) {
			val effect = regel["effect"] as JsonObject
			val scope = regel["scope"] as? JsonObject ?: JsonObject(emptyMap())
			if (tekst(effect["direct_play"]) == "deny") extra += if (videoScope(scope) || audioVelden(scope).isEmpty()) {
				scoped(scope, CodecType.VIDEO, listOf(ProfileCondition(ProfileConditionType.LESS_THAN_EQUAL, ProfileConditionValue.WIDTH, "0", true)))
			} else {
				scoped(scope, CodecType.VIDEO_AUDIO, listOf(ProfileCondition(ProfileConditionType.LESS_THAN_EQUAL, ProfileConditionValue.AUDIO_CHANNELS, "0", true)))
			}
			val opties = effect["options"] as? JsonObject ?: JsonObject(emptyMap())
			val bereiken = buildList {
				if (opties.uit("supportsHdr10")) addAll(hdr10Bereiken)
				if (opties.uit("supportsHlg")) addAll(hlgBereiken)
				if (opties.uit("supportsDolbyVision")) addAll(dvBereiken)
			}.distinct()
			if (bereiken.isNotEmpty()) extra += CodecProfile(
				type = CodecType.VIDEO,
				conditions = listOf(ProfileCondition(ProfileConditionType.NOT_EQUALS, ProfileConditionValue.VIDEO_RANGE_TYPE, bereiken.joinToString("|"), false)),
				applyConditions = listOf(ProfileCondition(ProfileConditionType.EQUALS_ANY, ProfileConditionValue.VIDEO_RANGE_TYPE, bereiken.joinToString("|"), false)),
			)
			if (opties.uit("supportsDts")) weg += listOf("dts", "dca")
			if (opties.uit("supportsTrueHd")) weg += "truehd"
			if (opties.uit("enablePgsRender")) geenPgsIngebed = true
			(opties["maxAudioChannels"] as? JsonPrimitive)?.intOrNull?.let { kanalen ->
				extra += CodecProfile(
					type = CodecType.VIDEO_AUDIO,
					conditions = listOf(ProfileCondition(ProfileConditionType.LESS_THAN_EQUAL, ProfileConditionValue.AUDIO_CHANNELS, kanalen.toString(), false)),
					applyConditions = emptyList(),
				)
			}
			val voorwaarden = (effect["codec_conditions"] as? JsonArray).orEmpty().mapNotNull(::voorwaarde)
			val (audio, video) = voorwaarden.partition { it.property in audioEigenschappen }
			if (video.isNotEmpty()) extra += scoped(scope, CodecType.VIDEO, video)
			if (audio.isNotEmpty()) extra += scoped(scope, CodecType.VIDEO_AUDIO, audio)
		}
		if (weg.isNotEmpty()) {
			// Een lege codeclijst betekent voor de server "elke codec": een profiel dat leeg zou worden, valt daarom weg.
			fun zonder(lijst: String?) = lijst?.split(',')?.filterNot { it.trim().lowercase() in weg }?.joinToString(",")
			p = p.copy(
				directPlayProfiles = p.directPlayProfiles.mapNotNull { d ->
					zonder(d.audioCodec).let { if (it == "") null else d.copy(audioCodec = it) }
				},
				transcodingProfiles = p.transcodingProfiles.mapNotNull { t ->
					zonder(t.audioCodec).let { if (it == "") null else t.copy(audioCodec = it ?: t.audioCodec) }
				},
			)
		}
		if (geenPgsIngebed) p = p.copy(subtitleProfiles = p.subtitleProfiles.filterNot {
			it.format?.lowercase() in setOf("pgs", "pgssub") && it.method != SubtitleDeliveryMethod.ENCODE
		})
		return p.copy(codecProfiles = p.codecProfiles + extra)
	}

	private fun JsonObject.uit(naam: String) = (this[naam] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == false

	private fun videoScope(scope: JsonObject) = listOf("video_codec", "video_profile", "video_range", "max_height").any { scope.heeft(it) }
	private fun audioVelden(scope: JsonObject) = listOf("audio_codec", "audio_channels").filter { scope.heeft(it) }
	private fun JsonObject.heeft(naam: String) = this[naam].let { it != null && it !is JsonNull }

	/**
	 * Een codecprofiel dat alleen geldt binnen de scope van de regel (container, codec en de bekende stroomkenmerken).
	 * Een `direct_play: deny` krijgt een voorwaarde die voor elke stroom faalt (breedte of kanalen ≤ 0, verplicht).
	 */
	private fun scoped(scope: JsonObject, type: CodecType, voorwaarden: List<ProfileCondition>): CodecProfile {
		fun gelijk(eigenschap: ProfileConditionValue, veld: String) =
			scope[veld]?.let { (it as? JsonPrimitive)?.contentOrNull }?.let { ProfileCondition(ProfileConditionType.EQUALS, eigenschap, it, false) }
		val toepassen = if (type == CodecType.VIDEO) listOfNotNull(
			gelijk(ProfileConditionValue.VIDEO_PROFILE, "video_profile"),
			gelijk(ProfileConditionValue.VIDEO_RANGE_TYPE, "video_range"),
			gelijk(ProfileConditionValue.HEIGHT, "max_height"),
		) else listOfNotNull(gelijk(ProfileConditionValue.AUDIO_CHANNELS, "audio_channels"))
		return CodecProfile(
			type = type,
			conditions = voorwaarden,
			applyConditions = toepassen,
			codec = tekst(scope[if (type == CodecType.VIDEO) "video_codec" else "audio_codec"]),
			container = tekst(scope["container"]),
		)
	}
}
