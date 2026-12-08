package org.jellyfin.mobile.downloads

// JLC-0010: een blijvende weigering (uitgezet account, ingetrokken recht) is geen netwerkfout en wordt niet herhaald.

import io.kotest.core.spec.style.FunSpec
import io.kotest.matchers.shouldBe
import io.kotest.matchers.types.shouldNotBeInstanceOf
import java.io.IOException

class DownloadGeweigerdTests : FunSpec({
    test("401, 403 en 404 zijn blijvend geweigerd") {
        listOf(401, 403, 404).forEach { isBlijvendGeweigerd(it) shouldBe true }
    }

    test("serverfouten, tijdelijke fouten en succes blijven upstream-gedrag") {
        listOf(200, 206, 408, 416, 429, 500, 502, 503).forEach { isBlijvendGeweigerd(it) shouldBe false }
    }

    test("de weigering is geen IOException, zodat de wachtrij ERROR zet en niet opnieuw probeert") {
        DownloadRefusedException(403).shouldNotBeInstanceOf<IOException>()
    }
})
