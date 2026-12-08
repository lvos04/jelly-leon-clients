package org.jellyfin.mobile.player.ui.playermenuhelper

import android.widget.Button
import androidx.annotation.StringRes
import androidx.core.os.ConfigurationCompat
import androidx.core.view.isVisible
import org.jellyfin.mobile.R
import org.jellyfin.sdk.model.api.MediaSegmentDto
import org.jellyfin.sdk.model.api.MediaSegmentType

// JLC-0009: knoptekst per segmenttype; andere talen dan nl/en en onbekende typen houden de upstream-tekst.
@StringRes
fun skipMediaSegmentTekst(type: MediaSegmentType?, taal: String): Int {
    if (taal != "nl" && taal != "en") return R.string.skip_media_segment
    return when (type) {
        MediaSegmentType.INTRO -> R.string.jellyleon_skip_intro
        MediaSegmentType.RECAP -> R.string.jellyleon_skip_recap
        MediaSegmentType.OUTRO -> R.string.jellyleon_skip_outro
        MediaSegmentType.PREVIEW -> R.string.jellyleon_skip_preview
        MediaSegmentType.COMMERCIAL -> R.string.jellyleon_skip_commercial
        else -> R.string.skip_media_segment
    }
}

class SkipMediaSegmentButton(private val skipMediaSegmentButton: Button, callback: (mediaSegment: MediaSegmentDto?) -> Unit) {
    private var mediaSegment: MediaSegmentDto? = null

    init {
        skipMediaSegmentButton.setOnClickListener {
            callback(mediaSegment)
        }
    }

    fun showSkipSegmentButton(mediaSegmentDto: MediaSegmentDto) {
        mediaSegment = mediaSegmentDto
        skipMediaSegmentButton.setText(
            // ConfigurationCompat: Configuration.locales bestaat pas vanaf API 24, minSdk is 21
            skipMediaSegmentTekst(
                mediaSegmentDto.type,
                ConfigurationCompat.getLocales(skipMediaSegmentButton.resources.configuration)[0]?.language.orEmpty(),
            ),
        ) // JLC-0009
        skipMediaSegmentButton.isVisible = true
    }

    fun hideSkipSegmentButton() {
        mediaSegment = null
        skipMediaSegmentButton.isVisible = false
    }
}
