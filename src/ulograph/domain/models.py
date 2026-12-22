"""Kontrak data inti sistem UloGraph berbasis Pydantic v2.

Seluruh model dan validator di berkas ini memetakan langsung:
- Elemen desain (Tabel 3.7 & C.1) dan fitur visual S1-S5, C1-C4 (Subbab 3.5-3.6)
- Provenance ekstraksi, auto-versioning, & relasi fitur (Subbab 3.8.2)
- Korpus klaim budaya, status, & riwayat penilaian (Subbab 3.8.3 & Tabel 3.9)
- Pra-validasi konsisten dengan aturan SHACL (Subbab 3.8.4)
- Struktur dan jejak IRI draf lembar pola kerja (Subbab 3.9 & Tabel 3.11)
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator


# ============================================================================
# 1. Enumerasi Domain
# ============================================================================


class UlosType(str, Enum):
    HARUNGGUAN = "Harungguan"
    SADUM = "Sadum"
    PUCA = "Puca"


class ModuleFunction(str, Enum):
    MODUL_LIDI = "modul_lidi"
    MODUL_PEWARNAAN = "modul_pewarnaan"
    UBAH_WARNA_MANUAL = "ubah_warna_manual"
    KRISTIK = "kristik"
    EDITOR = "editor"


class RecoverabilityStatus(str, Enum):
    EXACT = "exact"
    APPROXIMATE = "approximate"
    NOT_RECOVERABLE = "not_recoverable"
    NOT_APPLICABLE = "not_applicable"


class ClaimStatus(str, Enum):
    TERCATAT = "Tercatat"
    BERSUMBER = "Bersumber"
    TERKONFIRMASI = "Terkonfirmasi"


class ClaimEvidenceRelation(str, Enum):
    MENDUKUNG = "mendukung"
    BERTENTANGAN = "bertentangan"


class WeaverDecision(str, Enum):
    SESUAI = "sesuai"
    TIDAK_SESUAI = "tidak_sesuai"
    TIDAK_YAKIN = "tidak_yakin"


class ColorRole(str, Enum):
    DASAR = "dasar"
    MOTIF = "motif"
    AKSEN = "aksen"
    TEPI = "tepi"


class LajurKind(str, Enum):
    TEPI = "tepi"
    BADAN = "badan"
    PEMBATAS = "pembatas"


class FeatureRelationType(str, Enum):
    TURUNAN = "turunan"
    EMPIRIS = "empiris"


class WorksheetInfoSource(str, Enum):
    HASIL_EKSTRAKSI = "hasil_ekstraksi"
    PARAMETER = "parameter"
    SUMBER_TEKNIK = "sumber_teknik"
    KATALOG = "katalog"
    KONFIRMASI_PENENUN = "konfirmasi_penenun"
    KLAIM_BUDAYA = "klaim_budaya"
    TEMPLAT_LEMBAR = "templat_lembar"


# ============================================================================
# 2. Primitif Umum & Pengukuran Fitur
# ============================================================================


class BoundingBox(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class FeatureMeasurement(BaseModel):
    """Satu nilai fitur terukur dengan aturan SHACL status vs nilai (Subbab 3.8.4)."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(description="Kode fitur, misal S1, S2h, S2v, S3v, C2, C4_max.")
    value: float | str | dict[str, float] | list[Any] | None = None
    unit: str | None = Field(default=None, description="Misal ratio, sel, lidi, deltaE00.")
    status: RecoverabilityStatus
    status_reason: str | None = Field(
        default=None,
        description=(
            "Alasan status untuk CQ3, misal rasio sel ragu > 0.2, "
            "motif dan latar tidak terpisah, atau dua bagian motif berwarna sama."
        ),
    )

    @model_validator(mode="after")
    def validate_status_value_consistency(self) -> FeatureMeasurement:
        if self.status in (RecoverabilityStatus.EXACT, RecoverabilityStatus.APPROXIMATE):
            if self.value is None:
                raise ValueError(
                    f"Fitur '{self.code}' berstatus '{self.status.value}' wajib memiliki nilai."
                )
        elif self.status == RecoverabilityStatus.NOT_RECOVERABLE:
            if self.value is not None:
                raise ValueError(
                    f"Fitur '{self.code}' berstatus 'not_recoverable' tidak boleh memiliki nilai."
                )
        elif self.status == RecoverabilityStatus.NOT_APPLICABLE:
            if self.value is not None:
                raise ValueError(
                    f"Fitur '{self.code}' berstatus 'not_applicable' tidak boleh memiliki nilai."
                )
        return self


# ============================================================================
# 3. Lapisan Penghubung: Metadata Desain & Verifikasi Penenun
# ============================================================================


class DesignMetadata(BaseModel):
    """Identitas desain dari metadata (bukan ditebak dari piksel gambar)."""

    model_config = ConfigDict(extra="forbid")

    design_id: str = Field(min_length=1)
    ulos_type: UlosType
    design_name: str = Field(min_length=1)
    module_function: ModuleFunction
    dataset_group: Literal["A", "B"]
    source_file_path: str
    source_file_sha256: str = Field(min_length=64, max_length=64)
    image_format: Literal["PNG", "JPG", "SVG", "PDF"]
    width_px: int = Field(gt=0)
    height_px: int = Field(gt=0)
    has_alpha: bool = False
    compression_detected: bool = False
    module_params: dict[str, Any] = Field(
        default_factory=dict,
        description="Parameter modul asal, misal mode Lidi atau ketebalan benang Kristik.",
    )


class WeaverCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    weaver_id: str = Field(min_length=1)
    type_decision: WeaverDecision
    motif_decision: WeaverDecision
    color_decision: WeaverDecision
    notes: str | None = None
    checked_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class DesignVerification(BaseModel):
    """Verifikasi oleh dua penenun (Subbab 3.3)."""

    model_config = ConfigDict(extra="forbid")

    design_id: str
    checks: list[WeaverCheck] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _drop_computed_is_type_verified(cls, data: Any) -> Any:
        if isinstance(data, dict) and "is_type_verified" in data:
            data = dict(data)
            data.pop("is_type_verified", None)
        return data

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_type_verified(self) -> bool:
        """Terverifikasi jika minimal dua penenun menilai 'sesuai' pada kriteria jenis."""
        return len(self.checks) >= 2 and all(
            c.type_decision == WeaverDecision.SESUAI for c in self.checks[:2]
        )


# ============================================================================
# 4. Lapisan Fitur Visual: Fitur S1-S5, C1-C4, Elemen Desain, Artefak, Provenance
# ============================================================================


class StructuralFeatures(BaseModel):
    """Kelompok fitur struktural S1-S5 (Subbab 3.5.2)."""

    model_config = ConfigDict(extra="forbid")

    s1_density: FeatureMeasurement
    s2h_horizontal_thickness: FeatureMeasurement
    s2v_vertical_thickness: FeatureMeasurement
    s2_lidi_mapping_status: RecoverabilityStatus = RecoverabilityStatus.APPROXIMATE
    s3h_horizontal_periodicity: FeatureMeasurement
    s3v_vertical_periodicity: FeatureMeasurement
    s4_component_count: FeatureMeasurement
    s4_small_motif_ratio: FeatureMeasurement
    s4_shape_diversity: FeatureMeasurement
    s5_unique_row_ratio: FeatureMeasurement
    s5_mean_hamming_distance: FeatureMeasurement

    # Hitungan mentah dari sel tidak ragu untuk cek hubungan turunan S1 vs S2h
    n_active_cells: int | None = Field(default=None, ge=0)
    n_non_ambiguous_cells: int | None = Field(default=None, ge=0)
    n_horizontal_runs: int | None = Field(default=None, ge=0)
    n_vertical_runs: int | None = Field(default=None, ge=0)


class ColorFeatures(BaseModel):
    """Kelompok fitur warna C1-C4 (Tabel 3.6)."""

    model_config = ConfigDict(extra="forbid")

    c1_color_distribution: FeatureMeasurement
    c2_dominant_color: FeatureMeasurement
    c3_accent_colors: FeatureMeasurement
    c4_max_contrast_delta_e00: FeatureMeasurement
    c4_weighted_mean_contrast_delta_e00: FeatureMeasurement


class IdentityOrientationElement(BaseModel):
    """Elemen desain kelompok 1 (Subbab 3.7.1)."""

    model_config = ConfigDict(extra="forbid")

    ulos_type: UlosType
    design_id: str
    design_name: str
    orientation_vertical: Literal["top_to_bottom", "bottom_to_top"] = "top_to_bottom"
    orientation_horizontal: Literal["left_to_right", "right_to_left"] = "left_to_right"
    image_width_px: int = Field(gt=0)
    image_height_px: int = Field(gt=0)
    fabric_bbox: BoundingBox | None = None
    fabric_area_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    has_transparent_or_uniform_background: bool = False
    frame_detected: bool = False
    non_pattern_regions: list[BoundingBox] = Field(default_factory=list)
    status: RecoverabilityStatus


class PaletteCandidate(BaseModel):
    """Kandidat warna terdekat dari palet digital DiTenun C001-C035 (Subbab 3.7.2)."""

    model_config = ConfigDict(extra="forbid")

    palette_code: str
    equivalent_codes: list[str] = Field(
        default_factory=list,
        description="Untuk menampilkan C003 dan C005 bersamaan saat cocok.",
    )
    delta_e00: float = Field(ge=0.0)
    within_threshold: bool


class ColorSwatchItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    color_index: int = Field(ge=0)
    hex_code: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")
    rgb: tuple[int, int, int]
    cielab: tuple[float, float, float]
    area_ratio: float = Field(ge=0.0, le=1.0)
    lajur_ids: list[str] = Field(default_factory=list)
    roles: list[ColorRole] = Field(default_factory=list)
    nearest_candidates: list[PaletteCandidate] = Field(default_factory=list, max_length=3)
    has_close_palette_match: bool = False


class PaletteElement(BaseModel):
    """Elemen desain kelompok 2 (Subbab 3.7.2)."""

    model_config = ConfigDict(extra="forbid")

    colors: list[ColorSwatchItem] = Field(default_factory=list)
    ambiguous_pixel_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    status: RecoverabilityStatus
    status_reason: str | None = None


class LajurItem(BaseModel):
    """Satu lajur mendatar dari kiri ke kanan (Subbab 3.7.3)."""

    model_config = ConfigDict(extra="forbid")

    lajur_id: str
    order_index: int = Field(ge=0)
    row_start: int = Field(ge=0)
    row_end: int = Field(ge=0, description="Inklusif terhadap nomor baris grid.")
    kind: LajurKind
    gap_from_previous_rows: int = Field(default=0, ge=0)

    @model_validator(mode="before")
    @classmethod
    def _drop_computed_height_rows(cls, data: Any) -> Any:
        if isinstance(data, dict) and "height_rows" in data:
            data = dict(data)
            data.pop("height_rows", None)
        return data

    @computed_field  # type: ignore[prop-decorator]
    @property
    def height_rows(self) -> int:
        return self.row_end - self.row_start + 1

    @model_validator(mode="after")
    def validate_row_bounds(self) -> LajurItem:
        if self.row_end < self.row_start:
            raise ValueError(f"Lajur '{self.lajur_id}': row_end < row_start.")
        return self


class FabricAreaDivisionElement(BaseModel):
    """Elemen desain kelompok 3 dengan aturan SHACL lajur berurutan tanpa tumpang tindih."""

    model_config = ConfigDict(extra="forbid")

    lajurs: list[LajurItem] = Field(default_factory=list)
    left_border_cols: int = Field(default=0, ge=0)
    center_width_cols: int = Field(default=0, ge=0)
    right_border_cols: int = Field(default=0, ge=0)
    divider_lajur_ids: list[str] = Field(default_factory=list)
    status: RecoverabilityStatus
    status_reason: str | None = None

    @model_validator(mode="after")
    def validate_non_overlapping_sequential_lajurs(self) -> FabricAreaDivisionElement:
        for i in range(1, len(self.lajurs)):
            prev = self.lajurs[i - 1]
            curr = self.lajurs[i]
            if curr.order_index <= prev.order_index:
                raise ValueError("Urutan order_index lajur harus menaik secara ketat.")
            if curr.row_start <= prev.row_end:
                raise ValueError(
                    f"Lajur '{curr.lajur_id}' ({curr.row_start}..{curr.row_end}) "
                    f"tumpang tindih dengan '{prev.lajur_id}' ({prev.row_start}..{prev.row_end})."
                )
        return self


class MotifGroupItem(BaseModel):
    """Satu kelompok motif hasil pengelompokan IoU >= 0.9 di dalam lajur (Subbab 3.7.4)."""

    model_config = ConfigDict(extra="forbid")

    motif_group_id: str
    lajur_id: str
    occurrence_count: int = Field(ge=1)
    positions: list[BoundingBox] = Field(default_factory=list)
    relative_size_in_lajur: float = Field(ge=0.0, le=1.0)
    geometric_shape_desc: str = Field(
        description="Deskripsi geometris saja, tanpa penamaan motif budaya otomatis."
    )
    orientation: str
    repeat_unit_cols: int | None = Field(default=None, ge=1)
    repeat_distance_cols: int | None = Field(default=None, ge=1)
    symmetric_horizontal: bool = False
    symmetric_vertical: bool = False
    is_main_motif_candidate: bool = False
    is_distinct_non_repeating: bool = False


class MotifArtifactRef(BaseModel):
    """Rujukan artefak komponen motif dengan syarat jalur berkas & hash SHACL (Subbab 3.5.2 & 3.8.4)."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: str
    components_json_path: str
    components_json_sha256: str = Field(min_length=64, max_length=64)
    atlas_png_path: str
    atlas_png_sha256: str = Field(min_length=64, max_length=64)
    generated_by_activity_id: str


class MotifDetailElement(BaseModel):
    """Elemen desain kelompok 4 (Subbab 3.7.4)."""

    model_config = ConfigDict(extra="forbid")

    motif_groups: list[MotifGroupItem] = Field(default_factory=list)
    artifact: MotifArtifactRef | None = None
    status: RecoverabilityStatus
    status_reason: str | None = None


class DigitalGridElement(BaseModel):
    """Elemen desain kelompok 5 (Subbab 3.7.5); tabel grid disimpan sebagai berkas eksternal."""

    model_config = ConfigDict(extra="forbid")

    cell_width_px: int | None = Field(default=None, ge=1)
    cell_height_px: int | None = Field(default=None, ge=1)
    grid_rows: int | None = Field(default=None, ge=1)
    grid_cols: int | None = Field(default=None, ge=1)
    ambiguous_cell_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    ambiguous_sentinel: int = -1
    grid_file_path: str | None = None
    grid_file_sha256: str | None = Field(default=None, min_length=64, max_length=64)
    row_color_runs_summary: list[str] = Field(default_factory=list)
    repeat_markers: list[dict[str, Any]] = Field(default_factory=list)
    simplified_grid_file_path: str | None = None
    simplified_changed_cells: int | None = Field(default=None, ge=0)
    status: RecoverabilityStatus
    status_reason: str | None = None


class DesignElements(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identity_orientation: IdentityOrientationElement
    palette: PaletteElement
    fabric_area_division: FabricAreaDivisionElement
    motif_detail: MotifDetailElement
    digital_grid: DigitalGridElement


class FeatureRelation(BaseModel):
    """Relasi antarfitur (turunan / empiris) sesuai aturan SHACL Subbab 3.8.2 & 3.8.4."""

    model_config = ConfigDict(extra="forbid")

    relation_id: str
    source_feature: str
    target_feature: str
    source_status: RecoverabilityStatus
    target_status: RecoverabilityStatus
    relation_type: FeatureRelationType
    value: float
    method: str
    sample_size_n: int | None = Field(default=None, ge=1)
    ci_95_low: float | None = None
    ci_95_high: float | None = None
    generated_by_activity_id: str

    @model_validator(mode="after")
    def validate_no_not_recoverable_endpoints(self) -> FeatureRelation:
        if (
            self.source_status == RecoverabilityStatus.NOT_RECOVERABLE
            or self.target_status == RecoverabilityStatus.NOT_RECOVERABLE
        ):
            raise ValueError(
                "Relasi fitur tidak boleh melibatkan fitur berstatus 'not_recoverable'."
            )
        return self


class ExtractionProvenance(BaseModel):
    """Catatan PROV-O aktivitas ekstraksi (Subbab 2.5.3 & 3.8.2)."""

    model_config = ConfigDict(extra="forbid")

    activity_id: str
    method_version: str
    config_version: str
    parameters: dict[str, Any]
    random_seed: int
    executed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    agent_name: str = "ulograph-pipeline"
    source_image_sha256: str = Field(min_length=64, max_length=64)


class FeatureProfile(BaseModel):
    """Artefak utama keluaran RM1 (JSON) yang menjadi masukan KG RM2."""

    model_config = ConfigDict(extra="forbid")

    profile_id: str
    version: int = Field(default=1, ge=1)
    previous_profile_id: str | None = None
    design_metadata: DesignMetadata
    provenance: ExtractionProvenance
    structural_features: StructuralFeatures
    color_features: ColorFeatures
    design_elements: DesignElements
    feature_relations: list[FeatureRelation] = Field(default_factory=list)

    def check_derived_s1_s2h_consistency(self, tolerance: float = 0.001) -> bool | None:
        """Memeriksa identitas S1 = (N_rangkaian * S2h) / N_tidak_ragu (Subbab 3.8.2)."""
        sf = self.structural_features
        if (
            sf.s1_density.value is None
            or sf.s2h_horizontal_thickness.value is None
            or sf.n_horizontal_runs is None
            or not sf.n_non_ambiguous_cells
        ):
            return None
        lhs = float(sf.s1_density.value)
        rhs = (sf.n_horizontal_runs * float(sf.s2h_horizontal_thickness.value)) / sf.n_non_ambiguous_cells
        return abs(lhs - rhs) <= tolerance


# ============================================================================
# 5. Lapisan Klaim Budaya (Subbab 3.8.3, Tabel 3.9, & SHACL 3.8.4)
# ============================================================================


class ClaimEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(min_length=1)
    citation: str = Field(min_length=1)
    page: str = Field(min_length=1)
    quote: str = Field(min_length=1)
    relation: ClaimEvidenceRelation


class ClaimAssessmentRecord(BaseModel):
    """Riwayat perubahan status klaim untuk menjawab CB5."""

    model_config = ConfigDict(extra="forbid")

    assessment_id: str
    reviewer_name: str = Field(min_length=1)
    reviewed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    previous_status: ClaimStatus | None = None
    new_status: ClaimStatus
    decision: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class CulturalClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str
    ulos_type: UlosType
    category: str = Field(
        description="Misal: asal_dan_arti_nama, motif_penyusun, warna_dasar, fungsi, konteks_pemberian, variasi_nama."
    )
    statement: str = Field(min_length=1)
    origin: str | None = Field(
        default=None,
        description="Wajib 'Ulospedia' jika berasal dari Ulospedia atau seed internal.",
    )
    context_ceremony: str | None = None
    context_group: str | None = None
    context_place: str | None = None
    status: ClaimStatus
    evidences: list[ClaimEvidence] = Field(default_factory=list)
    assessments: list[ClaimAssessmentRecord] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _drop_computed_eligible_for_worksheet(cls, data: Any) -> Any:
        if isinstance(data, dict) and "eligible_for_worksheet" in data:
            data = dict(data)
            data.pop("eligible_for_worksheet", None)
        return data

    @computed_field  # type: ignore[prop-decorator]
    @property
    def eligible_for_worksheet(self) -> bool:
        """Hanya klaim Bersumber atau Terkonfirmasi yang boleh tampil di lembar (Tabel 3.9)."""
        return self.status in (ClaimStatus.BERSUMBER, ClaimStatus.TERKONFIRMASI)

    @model_validator(mode="after")
    def validate_claim_shacl_rules(self) -> CulturalClaim:
        if self.status == ClaimStatus.TERCATAT and not self.origin:
            raise ValueError("Klaim berstatus 'Tercatat' wajib mencatat asal klaim (misal 'Ulospedia').")
        if self.status == ClaimStatus.BERSUMBER and len(self.evidences) < 1:
            raise ValueError(
                "Klaim berstatus 'Bersumber' wajib memiliki minimal satu kutipan bukti dengan halaman dan relasi."
            )
        if self.status == ClaimStatus.TERKONFIRMASI:
            confirmed = [
                a for a in self.assessments if a.new_status == ClaimStatus.TERKONFIRMASI
            ]
            if not confirmed:
                raise ValueError(
                    "Klaim berstatus 'Terkonfirmasi' wajib memiliki catatan peninjau, tanggal, dan keputusan."
                )
        return self


# ============================================================================
# 6. Draf Lembar Pola Kerja & Jejak IRI (Subbab 3.9 & Tabel 3.11)
# ============================================================================


class ProductionScaleParams(BaseModel):
    """Parameter opsional dari pengguna/bawaan untuk Halaman 1-2 & 7 lembar (bukan hasil ekstraksi gambar)."""

    model_config = ConfigDict(extra="forbid")

    product_type: str = "sarung"
    base_technique: str = "Tenun dasar polos + sungkit (mamutik) dengan lidi"
    fabric_width_cm: float = Field(gt=0)
    fabric_length_cm: float = Field(gt=0)
    warp_density_per_cm: float = Field(gt=0)
    weft_density_per_cm: float = Field(gt=0)
    tie_allowance_cm: float = Field(default=30.0, ge=0)
    end_fringe_cm: float = Field(default=6.0, ge=0)
    plain_weft_between_sungkit: bool = True
    is_default_assumption: bool = True


class WorksheetSectionTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_number: int = Field(ge=1, le=9)
    section_title: str
    included: bool
    info_sources: list[WorksheetInfoSource]
    recoverability_status: RecoverabilityStatus | None = None
    source_iris: list[str] = Field(default_factory=list)
    omission_reason: str | None = None


class WorksheetRecord(BaseModel):
    """Metadata satu versi draf lembar pola kerja untuk CQ5 dan E6."""

    model_config = ConfigDict(extra="forbid")

    worksheet_id: str
    design_id: str
    version: int = Field(ge=1)
    source_profile_id: str
    source_profile_iri: str
    previous_version_iri: str | None = None
    pdf_path: str
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    requires_weaver_review: Literal[True] = True
    disclaimer_text: str = (
        "Draf ini merupakan representasi digital awal dan memerlukan pemeriksaan penenun "
        "sebelum digunakan sebagai panduan produksi."
    )
    section_traces: list[WorksheetSectionTrace] = Field(min_length=9, max_length=9)

    @model_validator(mode="after")
    def validate_revision_chain(self) -> WorksheetRecord:
        if self.version > 1 and not self.previous_version_iri:
            raise ValueError(
                "Revisi draf lembar pola kerja (version > 1) wajib terhubung ke previous_version_iri."
            )
        return self