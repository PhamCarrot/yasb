# pyright: reportPrivateUsage=false

import ast
import json
import typing
from functools import cache
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import BaseModel

from core.validation.widgets.yasb.audio_visualizer import AudioVisualizerConfig
from core.validation.widgets.yasb.media_v2 import MediaLyricsConfig, MediaV2Config

HERE = Path(__file__).parent
SNAPSHOTS = HERE / "snapshots"
FIXTURES = HERE / "fixtures"

O = "test_media_v2_options.py"
V = "test_audio_visualizer_options.py"
M = "test_media_v2.py"
L = "test_media_lyrics_ui.py"
F = "test_media_fidelity.py"
S = "test_media_sections.py"
G = "test_media_popup_geometry.py"
A = "test_equalizer_apply.py"
W = "test_equalizer_apo_ownership.py"
N = "test_media_native_owner.py"
R = "test_media_lyrics_owner.py"

BAR_METRICS = f"{O}::test_bar_metrics_follow_scale_artwork_size_controls_size_layout_and_compact"
BAR_SCROLL = f"{O}::test_bar_scrolling_label_controls_title_marquee"
POPUP_SHELL = f"{O}::test_popup_window_effects_forward_to_the_blur_shell"
POPUP_POSITION = f"{O}::test_popup_position_uses_alignment_direction_and_scaled_offsets"
POPUP_HEIGHT = f"{O}::test_popup_natural_height_follows_artwork_equalizer_and_separator"
POPUP_SCROLL = f"{O}::test_popup_scroll_title_artist_and_scrolling_label"
LYRIC_STYLE = (
    f"{O}::test_lyrics_style_blocks_resolve_variants_decorations_opacity_and_scale",
    f"{L}::test_font_variants_decorations_and_backgrounds_follow_the_state",
    f"{L}::test_state_styles_apply_per_side_and_keep_existing_precedence",
)
LYRIC_PROVIDERS = (
    f"{O}::test_lyrics_auto_lookup_and_provider_configuration",
    f"{O}::test_lyrics_active_provider_order",
)
DISC_EFFECTS = f"{O}::test_disc_effects_select_capture_and_clock"
EQ_PRESET = f"{O}::test_equalizer_preset_and_custom_bands_set_the_initial_curve"
EQ_EFFECT = f"{O}::test_equalizer_preset_effect_and_effect_speed"
EQ_MOTION = (
    f"{O}::test_equalizer_preset_motion_configures_band_travel",
    f"{F}::test_preset_motion_total_travel_is_bounded",
)
APO_SNAPSHOT = f"{O}::test_equalizer_apo_options_snapshot_into_write_options"
BACKGROUND_KEY = f"{O}::test_background_mode_image_and_blur_radius_key_the_worker"
AMBIENT = f"{O}::test_background_ambient_motion_and_paused_opacity"
HOTKEYS = f"{O}::test_keybinding_actions_dispatch_through_the_widget_hotkey_route"
VIZ_SHAPE = (
    f"{V}::test_style_height_and_shape_options_size_the_canvas",
    f"{V}::test_bars_paint_floor_or_centre_anchored_columns",
    f"{V}::test_dots_light_slots_from_the_floor_or_centre",
    f"{V}::test_waves_fill_a_floor_or_centre_anchored_curve",
)
VIZ_ANALYZER = f"{V}::test_analyzer_options"
VIZ_SCROLL = f"{V}::test_scrolling_options_reach_the_marquee"
VIZ_LABEL = (
    f"{V}::test_label_template_separator_and_max_label_length",
    f"{V}::test_label_follows_the_selected_session_and_metadata",
)
VIZ_HOTKEYS = f"{V}::test_callbacks_and_keybindings_route_through_the_base_widget"

LYRIC_SIDES = {
    f"popup.lyrics.style.{side}.{option}": LYRIC_STYLE
    for side in ("before", "current", "after")
    for option in ("bold", "italic", "underline", "strikethrough", "opacity", "scale")
}

MEDIA_V2_OPTIONS: dict[str, tuple[str, ...]] = {
    "class_name": (
        f"{O}::test_class_name_extends_widget_classes",
        f"{M}::test_media_v2_registers_compatible_callbacks_and_bar_identities",
    ),
    "hide_empty": (
        f"{O}::test_hide_empty_reveals_with_a_session_and_collapses_without",
        f"{O}::test_hide_empty_disabled_keeps_an_empty_presentation",
    ),
    "compact": (BAR_METRICS, f"{O}::test_toggle_compact_switches_class_and_animates_compact_amount"),
    "layout": (BAR_METRICS,),
    "artwork_shape": (f"{O}::test_artwork_shape_clips_the_bar_cover",),
    "controls_shape": (f"{O}::test_controls_shape_applies_to_bar_and_popup_transport",),
    "scale": (
        BAR_METRICS,
        POPUP_HEIGHT,
        f"{O}::test_popup_controls_size_scales_transport",
        f"{O}::test_border_radius_scales_into_styles_popup_border_and_popup_controls",
        f"{G}::test_viewport_preserves_content_and_reaches_last_control",
    ),
    "artwork_size": (BAR_METRICS,),
    "border_radius": (f"{O}::test_border_radius_scales_into_styles_popup_border_and_popup_controls",),
    "font_family": (f"{O}::test_font_family_is_escaped_into_default_styles",),
    "use_default_styles": (
        f"{O}::test_use_default_styles_owns_widget_and_popup_stylesheets",
        f"{O}::test_use_default_styles_false_installs_scoped_section_fallbacks",
    ),
    "scrolling_label.enabled": (BAR_SCROLL,),
    "scrolling_label.speed": (BAR_SCROLL,),
    "scrolling_label.delay": (BAR_SCROLL,),
    "controls.size": (BAR_METRICS,),
    "popup.blur": (POPUP_SHELL,),
    "popup.round_corners": (POPUP_SHELL,),
    "popup.round_corners_type": (POPUP_SHELL,),
    "popup.border_color": (POPUP_SHELL,),
    "popup.alignment": (POPUP_POSITION,),
    "popup.direction": (POPUP_POSITION,),
    "popup.offset_top": (POPUP_POSITION,),
    "popup.offset_left": (POPUP_POSITION,),
    "popup.show_equalizer": (POPUP_HEIGHT,),
    "popup.scroll_title": (POPUP_SCROLL,),
    "popup.scroll_artist": (POPUP_SCROLL,),
    "popup.scrolling_label.speed": (POPUP_SCROLL,),
    "popup.scrolling_label.delay": (POPUP_SCROLL,),
    "popup.progress.smoothing_ms": (f"{O}::test_progress_smoothing_projects_the_playhead",),
    "popup.progress.show_handle": (f"{O}::test_progress_show_handle_controls_the_seek_thumb",),
    "popup.controls.size": (f"{O}::test_popup_controls_size_scales_transport",),
    "popup.artwork_position": (f"{O}::test_artwork_position_orders_disc_and_details", POPUP_HEIGHT),
    "popup.detail_order": (f"{O}::test_detail_order_selects_and_orders_details",),
    "popup.timestamps": (f"{O}::test_timestamps_place_elapsed_and_duration",),
    "popup.time_display": (f"{O}::test_time_display_formats_the_duration_label",),
    "popup.equalizer_position": (f"{O}::test_equalizer_position_places_sections_above_or_below_the_player",),
    "popup.show_separator": (POPUP_HEIGHT,),
    "popup.lyrics.alignment": (
        f"{O}::test_lyrics_horizontal_margin_and_alignment_place_rows",
        f"{L}::test_lyrics_view_uses_configured_rendering_and_visibility",
    ),
    "popup.lyrics.center_position": (f"{O}::test_lyrics_center_position_sizes_the_leading_and_trailing_space",),
    "popup.lyrics.lines_before": (f"{O}::test_lyrics_lines_before_and_after_hide_distant_rows",),
    "popup.lyrics.lines_after": (f"{O}::test_lyrics_lines_before_and_after_hide_distant_rows",),
    "popup.lyrics.inactive_opacity": (
        f"{O}::test_lyrics_inactive_opacity_flattens_or_keeps_distance_fade",
        f"{L}::test_state_styles_apply_per_side_and_keep_existing_precedence",
    ),
    "popup.lyrics.font_family": (f"{O}::test_lyrics_font_options",),
    "popup.lyrics.font_size": (f"{O}::test_lyrics_font_options",),
    "popup.lyrics.font_weight": (f"{O}::test_lyrics_font_options",),
    "popup.lyrics.margins.horizontal": (f"{O}::test_lyrics_horizontal_margin_and_alignment_place_rows",),
    "popup.lyrics.margins.vertical": (f"{O}::test_lyrics_panel_margins_and_placeholder_spacing",),
    "popup.lyrics.margins.placeholder": (f"{O}::test_lyrics_panel_margins_and_placeholder_spacing",),
    "popup.lyrics.line_height": (f"{O}::test_lyrics_line_height_and_spacing_size_rows",),
    "popup.lyrics.line_spacing": (
        f"{O}::test_lyrics_line_height_and_spacing_size_rows",
        f"{O}::test_lyrics_panel_margins_and_placeholder_spacing",
    ),
    "popup.lyrics.animation_duration_ms": (f"{O}::test_lyrics_animation_duration_and_browse_return",),
    "popup.lyrics.browse_return_ms": (
        f"{O}::test_lyrics_animation_duration_and_browse_return",
        f"{L}::test_follow_browse_timeout_and_right_click",
    ),
    "popup.lyrics.drag_threshold": (f"{O}::test_lyrics_drag_threshold_separates_click_from_drag",),
    **LYRIC_SIDES,
    "popup.lyrics.style.background_radius": (f"{O}::test_lyrics_background_radius_and_padding",),
    "popup.lyrics.style.background_padding": (f"{O}::test_lyrics_background_radius_and_padding",),
    "popup.lyrics.glow.enabled": (f"{O}::test_lyrics_glow_options",),
    "popup.lyrics.glow.radius": (
        f"{O}::test_lyrics_glow_options",
        f"{L}::test_glow_halo_covers_the_text_plus_its_spread",
    ),
    "popup.lyrics.glow.strength": (f"{O}::test_lyrics_glow_options",),
    "popup.lyrics.glow.target": (f"{O}::test_lyrics_glow_options",),
    "popup.lyrics.word_highlight": (
        f"{O}::test_lyrics_word_highlight_line_sweep_and_sweep_fps",
        f"{L}::test_word_sweep_fills_each_word_by_its_own_progress",
    ),
    "popup.lyrics.sweep_softness": (f"{O}::test_lyrics_sweep_softness_widens_the_sung_edge",),
    "popup.lyrics.sweep_fps": (
        f"{O}::test_lyrics_word_highlight_line_sweep_and_sweep_fps",
        f"{L}::test_sweep_subscribes_only_while_visible_playing_and_on_screen",
    ),
    "popup.lyrics.unsung_opacity": (f"{O}::test_lyrics_unsung_opacity_dims_future_words",),
    "popup.lyrics.line_sweep": (
        f"{O}::test_lyrics_word_highlight_line_sweep_and_sweep_fps",
        f"{L}::test_line_sweep_is_presentation_only_and_capped",
    ),
    "popup.lyrics.line_sweep_max_ms": (f"{O}::test_lyrics_line_sweep_max_ms_caps_untimed_lines",),
    "popup.lyrics.auto_lookup": (f"{O}::test_lyrics_auto_lookup_and_provider_configuration",),
    "popup.lyrics.provider_order": LYRIC_PROVIDERS,
    "popup.lyrics.prefer_word_timed": (
        f"{O}::test_lyrics_auto_lookup_and_provider_configuration",
        f"{R}::test_line_timed_result_is_shown_then_upgraded_in_place",
    ),
    "popup.lyrics.better_lyrics_enabled": LYRIC_PROVIDERS,
    "popup.lyrics.musixmatch_enabled": LYRIC_PROVIDERS,
    "popup.lyrics.musixmatch_api_key": LYRIC_PROVIDERS,
    "popup.lyrics.request_spacing_ms": (
        f"{O}::test_lyrics_auto_lookup_and_provider_configuration",
        f"{R}::test_rate_limit_spacing_headers_and_last_demand_stops_retry",
    ),
    "popup.lyrics.request_timeout_ms": (f"{O}::test_lyrics_auto_lookup_and_provider_configuration",),
    "popup.disc.spin": (DISC_EFFECTS,),
    "popup.disc.visualizer": (DISC_EFFECTS, f"{O}::test_disc_visualizer_paints_radial_bars"),
    "popup.disc.rhythm": (DISC_EFFECTS, f"{O}::test_disc_rhythm_strength_scales_motion_targets"),
    "popup.disc.glow": (DISC_EFFECTS, f"{O}::test_disc_glow_and_glow_strength_paint_a_halo"),
    "popup.disc.rhythm_strength": (f"{O}::test_disc_rhythm_strength_scales_motion_targets",),
    "popup.disc.glow_strength": (f"{O}::test_disc_glow_and_glow_strength_paint_a_halo",),
    "popup.disc.framerate": (f"{O}::test_disc_framerate_drives_clock_and_capture",),
    "popup.equalizer.preset": (EQ_PRESET,),
    "popup.equalizer.custom_bands": (EQ_PRESET,),
    "popup.equalizer.preset_effect": (EQ_EFFECT,),
    "popup.equalizer.effect_speed": (EQ_EFFECT, f"{O}::test_equalizer_preset_motion_configures_band_travel"),
    "popup.equalizer.preset_motion.style": EQ_MOTION,
    "popup.equalizer.preset_motion.duration_ms": EQ_MOTION,
    "popup.equalizer.preset_motion.stagger_ms": EQ_MOTION,
    "popup.equalizer.preset_motion.easing": EQ_MOTION,
    "popup.equalizer.backend": (
        f"{O}::test_equalizer_backend_and_apo_enabled_gate_system_writes",
        f"{A}::test_visual_only_apply_and_discard_never_create_writer",
    ),
    "popup.equalizer.apo.enabled": (
        f"{O}::test_equalizer_backend_and_apo_enabled_gate_system_writes",
        f"{A}::test_apply_commits_one_complete_curve_and_discard_never_writes",
    ),
    "popup.equalizer.apo.target_device": (APO_SNAPSHOT,),
    "popup.equalizer.apo.processor": (
        APO_SNAPSHOT,
        f"{N}::test_default_graphic_eq_is_identical_and_never_loads_native",
    ),
    "popup.equalizer.apo.native_library": (
        APO_SNAPSHOT,
        f"{N}::test_missing_or_wrong_native_artifact_fails_before_parent_mutation",
    ),
    "popup.equalizer.apo.native_sha256": (
        APO_SNAPSHOT,
        f"{N}::test_missing_or_wrong_native_artifact_fails_before_parent_mutation",
    ),
    "popup.equalizer.apo.auto_preamp": (
        APO_SNAPSHOT,
        f"{W}::test_option_snapshot_endpoint_change_and_shared_failure_state",
    ),
    "popup.equalizer.apo.preamp_db": (
        APO_SNAPSHOT,
        f"{W}::test_option_snapshot_endpoint_change_and_shared_failure_state",
    ),
    "popup.equalizer.apo.write_debounce_ms": (APO_SNAPSHOT,),
    "popup.equalizer.apo.manage_include": (
        APO_SNAPSHOT,
        f"{W}::test_direct_transactions_include_parent_and_backup_serialization",
    ),
    "popup.audio.motion": (
        f"{O}::test_audio_motion_and_meters_options",
        f"{S}::test_reference_audio_motion_is_unchanged_and_off_track_colour_is_themable",
        f"{S}::test_enhanced_balance_animates_without_writes_and_reset_writes_once",
    ),
    "popup.audio.meters": (
        f"{O}::test_audio_motion_and_meters_options",
        f"{S}::test_meters_lease_only_while_active_playing_and_visible",
    ),
    "popup.background.mode": (BACKGROUND_KEY, AMBIENT, f"{O}::test_background_color_fills_the_surface_in_color_mode"),
    "popup.background.color": (f"{O}::test_background_color_fills_the_surface_in_color_mode",),
    "popup.background.image": (BACKGROUND_KEY,),
    "popup.background.blur_radius": (BACKGROUND_KEY, f"{O}::test_background_blur_radius_blurs_prepared_artwork"),
    "popup.background.ambient_motion": (AMBIENT,),
    "popup.background.ambient_paused_opacity": (AMBIENT,),
    "popup.border.framerate": (f"{O}::test_border_framerate_selects_clock",),
    "popup.border.charge_duration": (f"{O}::test_border_charge_and_rotation_durations",),
    "popup.border.rotation_duration": (f"{O}::test_border_charge_and_rotation_durations",),
    "callbacks": (
        f"{O}::test_default_callbacks_and_every_callback_action",
        f"{O}::test_mouse_buttons_dispatch_configured_callbacks",
        f"{O}::test_info_button_activation_runs_the_left_callback",
        f"{O}::test_wheel_switches_sessions",
    ),
    "keybindings.keys": (HOTKEYS,),
    "keybindings.action": (HOTKEYS,),
    "keybindings.screen": (HOTKEYS,),
}

AUDIO_VISUALIZER_OPTIONS: dict[str, tuple[str, ...]] = {
    "class_name": (f"{V}::test_class_name_extends_widget_classes",),
    "source": (
        f"{V}::test_source_selects_the_shared_capture_service",
        f"{M}::test_custom_widgets_and_legacy_adapter_share_selection",
    ),
    "style": VIZ_SHAPE,
    "height": VIZ_SHAPE,
    "smoothness": (VIZ_ANALYZER,),
    "sensitivity": (VIZ_ANALYZER,),
    "auto_gain": (VIZ_ANALYZER,),
    "framerate": (f"{V}::test_framerate_limits_rendering_fade_ticks_and_reader_claims",),
    "freq_min": (VIZ_ANALYZER, f"{V}::test_edge_fade_rejects_lists_without_two_values_and_clamps_negatives"),
    "freq_max": (VIZ_ANALYZER, f"{V}::test_edge_fade_rejects_lists_without_two_values_and_clamps_negatives"),
    "hide_idle": (
        f"{V}::test_hide_idle_collapses_until_audio_and_watches_idle_timeout",
        f"{V}::test_hide_idle_disabled_never_collapses",
        f"{M}::test_visualizer_idle_wakes_and_disc_capture_lease_balances",
    ),
    "hide_idle_after": (f"{V}::test_hide_idle_collapses_until_audio_and_watches_idle_timeout",),
    "channels": (
        f"{V}::test_channels_and_mono_option_select_captured_spectra",
        f"{V}::test_reverse_and_mirror_reach_layout_and_canvas",
    ),
    "mono_option": (f"{V}::test_channels_and_mono_option_select_captured_spectra",),
    "reverse": (
        f"{V}::test_reverse_and_mirror_reach_layout_and_canvas",
        f"{V}::test_reverse_orders_mono_and_stereo_bands",
    ),
    "mirror": (
        f"{V}::test_reverse_and_mirror_reach_layout_and_canvas",
        f"{V}::test_bars_paint_floor_or_centre_anchored_columns",
        f"{V}::test_dots_light_slots_from_the_floor_or_centre",
        f"{V}::test_waves_fill_a_floor_or_centre_anchored_curve",
    ),
    "edge_fade": (
        f"{V}::test_edge_fade_fades_columns_at_each_side",
        f"{V}::test_edge_fade_rejects_lists_without_two_values_and_clamps_negatives",
    ),
    "bars.count": VIZ_SHAPE,
    "bars.width": VIZ_SHAPE,
    "bars.gap": VIZ_SHAPE,
    "waves.width": VIZ_SHAPE,
    "dots.count": VIZ_SHAPE,
    "dots.size": VIZ_SHAPE,
    "dots.gap": VIZ_SHAPE,
    "show_label": (
        f"{V}::test_show_label_disabled_keeps_a_plain_canvas",
        f"{V}::test_show_label_stacks_a_click_through_label_over_the_canvas",
        f"{V}::test_label_does_not_change_capture_or_visualizer_metrics",
    ),
    "label": VIZ_LABEL,
    "separator": VIZ_LABEL,
    "max_label_length": (*VIZ_LABEL, f"{V}::test_max_label_length_caps_the_marquee_width"),
    "scrolling_label.enabled": (
        f"{V}::test_show_label_stacks_a_click_through_label_over_the_canvas",
        f"{V}::test_max_label_length_caps_the_marquee_width",
        f"{V}::test_label_template_separator_and_max_label_length",
    ),
    "scrolling_label.speed": (VIZ_SCROLL, f"{V}::test_scrolling_speed_sets_the_one_pixel_tick"),
    "scrolling_label.delay": (
        VIZ_SCROLL,
        f"{V}::test_scrolling_delay_holds_before_each_pass",
        f"{V}::test_hidden_marquee_stops_timers_and_restarts_on_show",
    ),
    "scrolling_label.style": (VIZ_SCROLL, f"{V}::test_scrolling_styles_advance_one_pixel_per_tick"),
    "scrolling_label.separator": (
        VIZ_SCROLL,
        f"{V}::test_scrolling_styles_advance_one_pixel_per_tick",
        f"{V}::test_short_text_does_not_scroll_and_has_no_separator",
    ),
    "scrolling_label.edge_fade": (VIZ_SCROLL, f"{V}::test_edge_fade_masks_only_scrolling_text"),
    "scrolling_label.fade_width": (VIZ_SCROLL, f"{V}::test_edge_fade_masks_only_scrolling_text"),
    "visualizer_opacity": (f"{V}::test_visualizer_opacity_dims_only_the_graph",),
    "keybindings.keys": (VIZ_HOTKEYS,),
    "keybindings.action": (VIZ_HOTKEYS,),
    "keybindings.screen": (VIZ_HOTKEYS,),
    "callbacks": (VIZ_HOTKEYS,),
}


def option_paths(model: type[BaseModel], prefix: str = "") -> list[str]:
    paths: list[str] = []
    for name, field in model.model_fields.items():
        nested = [
            candidate
            for candidate in (field.annotation, *typing.get_args(field.annotation))
            if isinstance(candidate, type) and issubclass(candidate, BaseModel)
        ]
        if nested and name != "callbacks":
            paths.extend(option_paths(nested[0], f"{prefix}{name}."))
        else:
            paths.append(prefix + name)
    return paths


@cache
def defined_tests(filename: str) -> frozenset[str]:
    tree = ast.parse((HERE / filename).read_text(encoding="utf-8"))
    return frozenset(
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith("test_")
    )


@pytest.mark.parametrize(
    ("model", "registry"),
    [(MediaV2Config, MEDIA_V2_OPTIONS), (AudioVisualizerConfig, AUDIO_VISUALIZER_OPTIONS)],
    ids=["media_v2", "audio_visualizer"],
)
def test_every_option_has_a_behaviour_test(model: type[BaseModel], registry: dict[str, tuple[str, ...]]) -> None:
    paths = option_paths(model)
    assert sorted(set(paths) - set(registry)) == []
    assert sorted(set(registry) - set(paths)) == []
    missing = [
        reference
        for references in registry.values()
        for reference in references
        if reference.split("::")[1] not in defined_tests(reference.split("::")[0])
    ]
    assert missing == []
    assert all(registry[path] for path in paths)


@pytest.mark.parametrize(
    ("model", "name"),
    [(MediaV2Config, "media_v2"), (AudioVisualizerConfig, "audio_visualizer")],
    ids=["media_v2", "audio_visualizer"],
)
def test_valid_config_domain_matches_snapshot(model: type[BaseModel], name: str) -> None:
    schema = json.loads((SNAPSHOTS / f"{name}.schema.json").read_text(encoding="utf-8"))
    assert model.model_json_schema() == schema


@pytest.mark.parametrize(
    ("model", "name"),
    [(MediaV2Config, "media_v2"), (AudioVisualizerConfig, "audio_visualizer")],
    ids=["media_v2", "audio_visualizer"],
)
def test_effective_defaults_match_snapshot(model: type[BaseModel], name: str) -> None:
    defaults = json.loads((SNAPSHOTS / f"{name}.defaults.json").read_text(encoding="utf-8"))
    assert model().model_dump(mode="json") == defaults


def owner_options(name: str) -> dict[str, Any]:
    widgets = yaml.safe_load((FIXTURES / "owner_media_widgets.yaml").read_text(encoding="utf-8"))
    return widgets[name]["options"]


@pytest.mark.parametrize(
    ("model", "name"),
    [(MediaV2Config, "media_v2"), (AudioVisualizerConfig, "audio_visualizer")],
    ids=["media_v2", "audio_visualizer"],
)
def test_owner_fixture_materializes_to_snapshot(model: type[BaseModel], name: str) -> None:
    effective = json.loads((SNAPSHOTS / f"owner_{name}.effective.json").read_text(encoding="utf-8"))
    assert model.model_validate(owner_options(name)).model_dump(mode="json") == effective


@pytest.mark.parametrize(
    ("alias", "canonical", "value"),
    [
        ("center_ratio", "center_position", 0.6),
        ("visible_lines_before", "lines_before", 3),
        ("visible_lines_after", "lines_after", 4),
        ("lines_behind", "lines_before", 5),
        ("linesBehind", "lines_before", 6),
        ("linesAfter", "lines_after", 7),
        ("inactiveOpacity", "inactive_opacity", 0.3),
        ("fontFamily", "font_family", "Consolas"),
        ("fontWeight", "font_weight", 500),
        ("lineHeight", "line_height", 40),
        ("lineSpacing", "line_spacing", 9),
        ("animation_ms", "animation_duration_ms", 900),
        ("return_delay_ms", "browse_return_ms", 1200),
        ("providers", "provider_order", ["netease"]),
    ],
)
def test_legacy_lyric_option_names_still_configure_lyrics(
    alias: str, canonical: str, value: object, caplog: pytest.LogCaptureFixture
) -> None:
    lyrics = MediaLyricsConfig.model_validate({alias: value})
    assert getattr(lyrics, canonical) == value
    default = MediaLyricsConfig().model_dump()[canonical]
    with caplog.at_level("WARNING", logger="MediaV2"):
        both = MediaLyricsConfig.model_validate({alias: value, canonical: default})
    assert getattr(both, canonical) == default
    assert f"'{alias}' is ignored because '{canonical}' is set" in caplog.text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ({"popup": {"placement": "screen"}}, {"offset_top": 52, "offset_left": 5}),
        ({"popup": {"placement": "screen", "bar_offset": 70, "edge_offset": 9}}, {"offset_top": 70, "offset_left": 9}),
        ({"popup": {"placement": "widget", "bar_offset": 70, "edge_offset": 9}}, {"offset_top": 70, "offset_left": 0}),
        ({"popup": {"widget_offset": 18, "bar_offset": 61}}, {"offset_top": 18, "offset_left": 0}),
        ({"popup": {"direction": "auto"}}, {"direction": "down"}),
        ({"popup": {"background": {"native_blur": False}}}, {"blur": False}),
        ({"popup": {"background": {"native_blur": "yes"}, "blur": False}}, {"blur": False}),
        ({"popup": {"scrolling": {"speed": 7, "delay": 8}}}, {"scrolling_label": {"speed": 7.0, "delay": 8}}),
    ],
)
def test_legacy_popup_vocabulary_maps_to_canonical_options(raw: dict[str, Any], expected: dict[str, Any]) -> None:
    popup = MediaV2Config.model_validate(raw).popup.model_dump()
    assert {key: popup[key] for key in expected} == expected


def test_legacy_bar_scrolling_and_removed_values_map_to_canonical_options() -> None:
    config = MediaV2Config.model_validate(
        {
            "bar_scrolling": {"enabled": False, "speed": 9, "delay": 1},
            "popup": {"background": {"mode": "qss"}, "equalizer": {"preset_effect": "blur_slide"}},
        }
    )
    assert config.scrolling_label.model_dump() == {"enabled": False, "speed": 9.0, "delay": 1}
    assert config.popup.background.mode == "color"
    assert config.popup.equalizer.preset_effect == "none"
