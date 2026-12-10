"""5D2A fixed field vocabulary, reviewed against native constructors/writers.

Not runtime-discovered. Optional lifecycle fields remain optional. This table
rejects extensions; it does NOT by itself prove field semantics or closure.
Dataclass fields are required. Core mutable required fields are checked by
native preflight and the explicit adapters. Unknown types remain unsupported.
"""
FIELD_ADAPTERS = {
    'abilities.Abilities': {
        "allowed": 'abilities'.split(),
        "required": 'abilities'.split(),
    },
    'action.Action': {
        "allowed": '_activity_started _atomic_acknowledged_boundary _atomic_effect_ids _atomic_lifecycle actor_id body_region break_arm_hand break_motion break_target_action_id break_unarmed break_weapon_id bull_rush_target_willing canceled_at cancellation_reason charge_continuation_source_id coup_motion disarm_hand disarm_motion disarm_weapon_id end_run_exit_position end_run_movement_conditions end_run_occupant_willing end_run_origin_cell end_run_origin_position end_run_phase_result end_run_rate end_run_target_cell end_run_target_position end_time event_type feint_motion feint_source_action_id grab_hand grapple_id grapple_position grip_id grip_location_m holder_hand holder_id id instrument_id location motion name new_facing new_posture object_grip_id object_motion parent_event_id pull_direction pull_object_anchor pull_target_willing reach resolution start_position start_time strategy target_id threat_at_schedule touch_action_id touch_willing trip_defender_ability trip_size_categories trip_source_action_id two_handed type universe'.split(),
        "required": 'actor_id end_time event_type instrument_id location name parent_event_id resolution start_time strategy target_id type universe'.split(),
    },
    'action_choice.ChoiceBook': {
        "allowed": '_choices _closed_drafts _counter _drafts _paused _registered _reservations _states _tokens encounter lock revision'.split(),
        "required": '_choices _closed_drafts _counter _drafts _paused _registered _reservations _states _tokens encounter lock'.split(),
    },
    'action_choice.ChoiceDraft': {
        "allowed": 'id members version'.split(),
        "required": 'id members version'.split(),
    },
    'action_choice.ChoiceMember': {
        "allowed": 'action key priority_penalty target_action_key'.split(),
        "required": 'action key priority_penalty target_action_key'.split(),
    },
    'action_choice.ChoiceView': {
        "allowed": 'action_ids first_start id state version'.split(),
        "required": 'action_ids first_start id state version'.split(),
    },
    'action_choice.Reservation': {
        "allowed": 'action_id boundary choice_id object_id start'.split(),
        "required": 'action_id boundary choice_id object_id start'.split(),
    },
    'action_choice._Accepted': {
        "allowed": 'members origin prepared signatures view'.split(),
        "required": 'members origin prepared signatures view'.split(),
    },
    'action_evaluation.ActionProposal': {
        "allowed": 'action_id actor_id defenses effects metadata outcome target_ids'.split(),
        "required": 'action_id actor_id defenses effects metadata outcome target_ids'.split(),
    },
    'action_evaluation.ActionView': {
        "allowed": 'actor_id boundary data family id instrument_id lifecycle nominal_end order priority start target_id'.split(),
        "required": 'actor_id boundary data family id instrument_id lifecycle nominal_end order priority start target_id'.split(),
    },
    'action_evaluation.AwarenessEffect': {
        "allowed": 'basis distance max_distance observed_id source_action_id target_id'.split(),
        "required": 'basis distance max_distance observed_id source_action_id target_id'.split(),
    },
    'action_evaluation.DamageEffect': {
        "allowed": 'amount component source_action_id target_id'.split(),
        "required": 'amount component source_action_id target_id'.split(),
    },
    'action_evaluation.StunEffect': {
        "allowed": 'duration_seconds source_action_id target_id'.split(),
        "required": 'duration_seconds source_action_id target_id'.split(),
    },
    'action_evaluation.SubdualEffect': {
        "allowed": 'amount source_action_id target_id'.split(),
        "required": 'amount source_action_id target_id'.split(),
    },
    'action_evaluation.DropObjectEffect': {
        "allowed": 'owner_id position source_action_id target_id'.split(),
        "required": 'owner_id position source_action_id target_id'.split(),
    },
    'action_evaluation.DisarmTakeEffect': {
        "allowed": 'actor_id hand owner_id source_action_id target_id'.split(),
        "required": 'actor_id hand owner_id source_action_id target_id'.split(),
    },
    'action_evaluation.DisarmLandingPendingEffect': {
        "allowed": 'actor_id margin maximum_landing_hexes origin_position owner_id source_action_id target_id'.split(),
        "required": 'actor_id margin maximum_landing_hexes origin_position owner_id source_action_id target_id'.split(),
    },
    'action_evaluation.GrappleStateEffect': {
        "allowed": 'actor_id hand kind next_check operation position source_action_id state_id target_id'.split(),
        "required": 'actor_id hand kind next_check operation source_action_id state_id target_id'.split(),
    },
    'action_evaluation.ObjectGripEffect': {
        "allowed": 'actor_hand actor_id grip_location_m holder_hand holder_id operation source_action_id state_id target_id'.split(),
        "required": 'actor_hand actor_id holder_hand holder_id operation source_action_id state_id target_id'.split(),
    },
    'action_evaluation.PositionEffect': {
        "allowed": 'position source_action_id target_id'.split(),
        "required": 'position source_action_id target_id'.split(),
    },
    'action_evaluation.InSituPositionEffect': {
        "allowed": 'kind source_action_id target_id value'.split(),
        "required": 'kind source_action_id target_id value'.split(),
    },
    'action_evaluation.PullMotionEffect': {
        "allowed": 'clipped_action_ids coupled_velocities source_action_id target_id velocity_m_s'.split(),
        "required": 'clipped_action_ids source_action_id target_id velocity_m_s'.split(),
    },
    'action_evaluation.BullRushMotionEffect': {
        "allowed": 'attacker_id attacker_mass_kg attacker_velocity_m_s axis common_axial_velocity_m_s defender_mass_kg defender_velocity_m_s source_action_id target_id'.split(),
        "required": 'attacker_id attacker_mass_kg attacker_velocity_m_s axis common_axial_velocity_m_s defender_mass_kg defender_velocity_m_s source_action_id target_id'.split(),
    },
    'action_evaluation.BullRushTerminationEffect': {
        "allowed": 'attacker_id source_action_id target_id'.split(),
        "required": 'attacker_id source_action_id target_id'.split(),
    },
    'action_evaluation.DefenseEffect': {
        "allowed": 'eligible kind source_action_id strike_id success'.split(),
        "required": 'eligible kind source_action_id strike_id success'.split(),
    },
    'action_evaluation.EffectIdentity': {
        "allowed": 'boundary channel encounter_id slot source_action_id'.split(),
        "required": 'boundary channel encounter_id slot source_action_id'.split(),
    },
    'action_evaluation.FatalEffect': {
        "allowed": 'source_action_id target_id'.split(),
        "required": 'source_action_id target_id'.split(),
    },
    'action_evaluation.IdentifiedEffect': {
        "allowed": 'effect identity'.split(),
        "required": 'effect identity'.split(),
    },
    'action_evaluation.PracticeEffect': {
        "allowed": 'experience skill source_action_id target_id'.split(),
        "required": 'experience skill source_action_id target_id'.split(),
    },
    'action_evaluation.ProtectionEffect': {
        "allowed": 'incoming intercepted layer passed source_action_id target_id'.split(),
        "required": 'incoming intercepted layer passed source_action_id target_id'.split(),
    },
    'action_settlement.TargetCandidate': {
        "allowed": 'actual_damage aware_of category fatal_effect_ids incoming observer_state outgoing_effect_ids practice_state projected_hp starting_hp target_id'.split(),
        "required": 'actual_damage aware_of category fatal_effect_ids incoming observer_state outgoing_effect_ids practice_state projected_hp starting_hp target_id'.split(),
    },
    'actiondictionary.ActionDefinition': {
        "allowed": 'is_melee name required_skill target_type'.split(),
        "required": 'is_melee name required_skill target_type'.split(),
    },
    'actiondictionary.ActionDictionary': {
        "allowed": 'actions'.split(),
        "required": 'actions'.split(),
    },
    'activities.RunAction': {
        "allowed": '_activity_started _atomic_acknowledged_boundary _atomic_effect_ids _atomic_lifecycle actor_id canceled_at cancellation_reason displacement end_time event_type id instrument_id location minimum_distance name parent_event_id practice_experience resolution start_position start_time strategy target_id type universe'.split(),
        "required": 'actor_id displacement end_time event_type instrument_id location minimum_distance name parent_event_id practice_experience resolution start_position start_time strategy target_id type universe'.split(),
    },
    'activities.SpotAction': {
        "allowed": '_activity_started _atomic_acknowledged_boundary _atomic_effect_ids _atomic_lifecycle _encounter actor_id canceled_at cancellation_reason declared_roll end_time event_type group_fully_visible id instrument_id ledger location location_ledger name object_ledger parent_event_id path_status resolution roll spotting_conditions start_position start_time strategy target_id threat_at_schedule type universe'.split(),
        "required": '_encounter actor_id declared_roll end_time event_type group_fully_visible instrument_id ledger location name parent_event_id path_status resolution roll spotting_conditions start_time strategy target_id type universe'.split(),
    },
    'armor.ArmorDefinition': {
        "allowed": 'armor_check_penalty cost defenses dexterity_check_penalty discovery_dc hardness height hit_points is_magical length obj_type ready_profiles tags weapon_categories weight width'.split(),
        "required": 'armor_check_penalty cost defenses dexterity_check_penalty discovery_dc hardness height hit_points is_magical length obj_type ready_profiles tags weapon_categories weight width'.split(),
    },
    'armor.ArmorDictionary': {
        "allowed": 'object_categories objects'.split(),
        "required": 'object_categories objects'.split(),
    },
    'armor.ArmorInstance': {
        "allowed": '_atomic_target_history current front_facing geometry id name original parent_container_id spatial_state top_facing type visual_occlusion'.split(),
        "required": 'current front_facing geometry name original parent_container_id spatial_state top_facing type visual_occlusion'.split(),
    },
    'atomic_publication.ObjectiveCommitProvenance': {
        "allowed": 'boundary consumers encounter_id key origins requesters revision'.split(),
        "required": 'boundary consumers encounter_id key origins requesters revision'.split(),
    },
    'atomic_publication.PublishedInterval': {
        "allowed": 'action_ids boundary committed effect_ids encounter_id inspection notification_intents rng_state'.split(),
        "required": 'action_ids boundary committed effect_ids encounter_id inspection notification_intents rng_state'.split(),
    },
    'atomic_publication.TargetIntervalRecord': {
        "allowed": 'boundary encounter_id state'.split(),
        "required": 'boundary encounter_id state'.split(),
    },
    'being.BeingDefinition': {
        # ObjectDefinition contributes a runtime ready_profiles=None default,
        # but Beings have no separate Ready operation and the BeingDefinition
        # constructor deliberately does not accept a Ready profile.
        "allowed": 'abilities actions alignment armor_class armor_id body_parts challenge_rating cost discovery_dc experience hardness height hit_dice hit_points immunities is_magical languages length max_speed obj_type physiology_id psionics race reactions ready_profiles resistances senses skills spells states tags traits vulnerabilities weapon_categories weight width'.split(),
        "required": 'abilities actions alignment armor_class armor_id body_parts challenge_rating cost discovery_dc experience hardness height hit_dice hit_points immunities is_magical languages length max_speed obj_type physiology_id psionics race reactions ready_profiles resistances senses skills spells states tags traits vulnerabilities weapon_categories weight width'.split(),
    },
    'being.BeingDictionary': {
        "allowed": 'object_categories objects'.split(),
        "required": 'object_categories objects'.split(),
    },
    'being.BeingInstance': {
        "allowed": '_arena_initial_profile _arena_perception_ledger _arena_search_object_ledger _atomic_target_history _posture _skill_practice_baselines alignment current current_armor_class effective_fitness exertion fatigue_level front_facing geometry hex_facing id name original parent_container_id personal_history physical_fatigue physiology_id possessions size_category skill_experience skill_use_history spatial_state strategy top_facing type visual_occlusion weapons'.split(),
        "required": '_posture _skill_practice_baselines current effective_fitness exertion fatigue_level front_facing geometry hex_facing name original parent_container_id personal_history physical_fatigue physiology_id possessions skill_experience skill_use_history spatial_state strategy top_facing type visual_occlusion weapons'.split(),
    },
    'conditional_attributes.ConditionalAttributes': {
        "allowed": '_committed _external _rng_for specifications'.split(),
        "required": '_committed _external _rng_for specifications'.split(),
    },
    'encounter.Encounter': {
        "allowed": '_active_fatigue_frame _advancing _atomic_interval_history _boundary_context _choice_book _coordinator_time _dispatching _disarm_landing_receipts _interval_start _native_rng_origin_state _physiology_registry _running _shield_allocation_choices _transactional_mode active_boundary awareness arena_activation arena_activation_enabled arena_movement_activation attack_dc being_list boundary_fault cancelled_action_list difficulty_class end_time event_type fatigue_frame_history finished_action_list id initiated initiation last_fatigue_frame last_processed_boundary local_frame location map name non_being_object_list parent_event_id pending_action_list start_time time type universe'.split(),
        "required": '_active_fatigue_frame _advancing _boundary_context _choice_book _coordinator_time _dispatching _disarm_landing_receipts _interval_start _physiology_registry _running _shield_allocation_choices active_boundary awareness arena_activation arena_activation_enabled arena_movement_activation attack_dc boundary_fault cancelled_action_list difficulty_class end_time event_type fatigue_frame_history initiated last_fatigue_frame last_processed_boundary location map name parent_event_id start_time type universe'.split(),
    },
    'encounter.EncounterInitiation': {
        "allowed": 'actor_id intent target_id time'.split(),
        "required": 'actor_id intent target_id time'.split(),
    },
    'encounter.ArenaActionActivation': {
        "allowed": 'activation_kind actor_id choice_id encounter_id time'.split(),
        "required": 'activation_kind actor_id choice_id encounter_id time'.split(),
    },
    'encounter.ArenaMovementActivation': {
        "allowed": 'activation_kind actor_id encounter_id movement_decision_id time'.split(),
        "required": 'activation_kind actor_id encounter_id movement_decision_id time'.split(),
    },
    'encounter_fatigue_bridge.FrozenFatigueFrame': {
        "allowed": '_profiles _views'.split(),
        "required": '_profiles _views'.split(),
    },
    'encounter_fatigue_bridge.FrozenFatigueView': {
        "allowed": 'b being_id check_modifier physiology_id q'.split(),
        "required": 'b being_id check_modifier physiology_id q'.split(),
    },
    'encounter_inspection.CommittedBoundaryRecord': {
        "allowed": 'action_anchors actions effects end entities objective objective_use participants projectile_states recipients schedule start starts target_anchors'.split(),
        "required": 'action_anchors actions effects end entities objective objective_use participants projectile_states recipients schedule start starts target_anchors'.split(),
    },
    'encounter_inspection.EntityInspection': {
        "allowed": 'category name obj_type position pre_action'.split(),
        "required": 'category name obj_type position pre_action'.split(),
    },
    'event.Event': {
        "allowed": 'end_time event_type id location name parent_event_id start_time type universe'.split(),
        "required": 'end_time event_type location name parent_event_id start_time type universe'.split(),
    },
    'exertion.Exertion': {
        "allowed": 'accumulated_exertion activity_level check_periods end_time fatigue_level fatigue_levels load_level start_time'.split(),
        "required": 'accumulated_exertion activity_level check_periods end_time fatigue_level fatigue_levels load_level start_time'.split(),
    },
    'experience.BatchSkillUse': {
        "allowed": 'action_id being_id exercises experience level_after level_before outcome skill_name time'.split(),
        "required": 'action_id being_id exercises experience level_after level_before outcome skill_name time'.split(),
    },
    'experience.SkillUse': {
        "allowed": 'action_id experience level_after level_before outcome skill_name time'.split(),
        "required": 'action_id experience level_after level_before outcome skill_name time'.split(),
    },
    'field_interpretation.FieldInterpretation': {
        "allowed": 'observation_id observer_id rejected_candidates reports skill_level skill_name'.split(),
        "required": 'observation_id observer_id rejected_candidates reports skill_level skill_name'.split(),
    },
    'field_interpretation.FieldInterpreter': {
        "allowed": 'expert_level skill_name'.split(),
        "required": 'expert_level skill_name'.split(),
    },
    'field_observation.BeliefLedger': {
        "allowed": '_belief_history _current_reassessments _evidence _inquiry_history _interpretations _reassessments communication_log observer_id'.split(),
        "required": '_belief_history _current_reassessments _evidence _inquiry_history _interpretations _reassessments communication_log observer_id'.split(),
    },
    'field_observation.BeliefRevision': {
        "allowed": 'category disputed estimate evidence_ids group_id time trigger trigger_observation_id'.split(),
        "required": 'category disputed estimate evidence_ids group_id time trigger trigger_observation_id'.split(),
    },
    'field_observation.CountReport': {
        "allowed": 'estimate uncertainty'.split(),
        "required": 'estimate uncertainty'.split(),
    },
    'field_observation.EvidenceReassessment': {
        "allowed": 'interpretation observation_id time'.split(),
        "required": 'interpretation observation_id time'.split(),
    },
    'field_observation.FieldObservation': {
        "allowed": 'dubious_candidates focus_category group_id id mode observer_id position_uncertainty_m reported_position reports time'.split(),
        "required": 'dubious_candidates focus_category group_id id mode observer_id position_uncertainty_m reported_position reports time'.split(),
    },
    'field_observation.InquiryProposal': {
        "allowed": 'category evidence_ids group_id observer_id reason time'.split(),
        "required": 'category evidence_ids group_id observer_id reason time'.split(),
    },
    'field_observation.InquiryRecord': {
        "allowed": 'action_id proposal'.split(),
        "required": 'action_id proposal'.split(),
    },
    'frozen_practice.CandidatePracticeUse': {
        "allowed": 'action_id effect_identity experience nominal_end outcome resolved_at skill_name'.split(),
        "required": 'action_id effect_identity experience nominal_end outcome resolved_at skill_name'.split(),
    },
    'frozen_practice.CandidateSkillTransition': {
        "allowed": 'baseline being_id effect_ids experience_after experience_before level_after level_before skill_name time'.split(),
        "required": 'baseline being_id effect_ids experience_after experience_before level_after level_before skill_name time'.split(),
    },
    'frozen_practice.PracticeProjection': {
        "allowed": 'baselines being_id exercises history_revision ordinary_levels prior_uses skill_experience transitions weapon_levels'.split(),
        "required": 'baselines being_id exercises history_revision ordinary_levels prior_uses skill_experience transitions weapon_levels'.split(),
    },
    'group_observation.ObserveGroupAction': {
        "allowed": '_activity_started _atomic_acknowledged_boundary _atomic_effect_ids _atomic_lifecycle _encounter actor_id canceled_at cancellation_reason end_time event_type experience_policy field_interpretation field_observation focus_category id instrument_id interpreter ledger location name observer parent_event_id random_key resolution roll seed skill_level_used start_time strategy target_id type universe'.split(),
        "required": '_encounter actor_id end_time event_type experience_policy field_interpretation field_observation focus_category instrument_id interpreter ledger location name observer parent_event_id random_key resolution roll seed skill_level_used start_time strategy target_id type universe'.split(),
    },
    'group_observation.SampledGroupObservation': {
        "allowed": 'coarse_range_m count_sigmas detailed_range_m focus_precision_factor max_ambiguous_dogs position_sigmas skill_precision_gain'.split(),
        "required": 'coarse_range_m count_sigmas detailed_range_m focus_precision_factor max_ambiguous_dogs position_sigmas skill_precision_gain'.split(),
    },
    'history_conversation.AskAboutPastAction': {
        "allowed": '_activity_started _atomic_acknowledged_boundary _atomic_effect_ids _atomic_lifecycle _encounter _pending_account actor_id canceled_at cancellation_reason end_time episode_time event_type generate heard_account id instrument_id location max_distance name newly_realized parent_event_id received_accounts resolution start_time strategy substituted_claim target_id topic type universe'.split(),
        "required": '_encounter _pending_account actor_id end_time episode_time event_type generate heard_account instrument_id location max_distance name newly_realized parent_event_id received_accounts resolution start_time strategy substituted_claim target_id topic type universe'.split(),
    },
    'history_conversation.HeardAccount': {
        "allowed": 'action_id claimed_time heard_at listener_id mode speaker_id topic words'.split(),
        "required": 'action_id claimed_time heard_at listener_id mode speaker_id topic words'.split(),
    },
    'interval_staging.AuthorityReference': {
        "allowed": 'identity key role'.split(),
        "required": 'identity key role'.split(),
    },
    'interval_staging.QueueProjection': {
        "allowed": 'action_states cancelled choice_states event_registrations finished pending reservations schedule_revision'.split(),
        "required": 'action_states cancelled choice_states event_registrations finished pending reservations schedule_revision'.split(),
    },
    'interval_staging.RegistrationIntent': {
        "allowed": 'accepted_packet action choice_id metadata signature_from_final_native_declaration'.split(),
        "required": 'accepted_packet action choice_id metadata signature_from_final_native_declaration'.split(),
    },
    'interval_staging.StartFence': {
        "allowed": 'metadata phase published_choices registered_action_ids started_action_ids time'.split(),
        "required": 'metadata phase published_choices registered_action_ids started_action_ids time'.split(),
    },
    'library.Library': {
        "allowed": 'action_dictionary armor_dictionary being_dictionary id name object_dictionary skill_dictionary type weapon_dictionary'.split(),
        "required": 'action_dictionary armor_dictionary being_dictionary name object_dictionary skill_dictionary type weapon_dictionary'.split(),
    },
    'melee_combat.MeleeStrike': {
        "allowed": '_activity_started _atomic_acknowledged_boundary _atomic_effect_ids _atomic_lifecycle _simultaneous_eligibility actor_id canceled_at cancellation_reason charge combat_result defended_by encounter end_time event_type feint_source_action_id hit_type id instrument_id location name parent_event_id reach resolution shield_bash shield_hand start_time strategy target_id threat_at_schedule two_handed type universe'.split(),
        "required": '_simultaneous_eligibility actor_id combat_result defended_by encounter end_time event_type hit_type instrument_id location name parent_event_id reach resolution shield_bash start_time strategy target_id two_handed type universe'.split(),
    },
    'melee_defense.MeleeDefense': {
        "allowed": '_activity_started _atomic_acknowledged_boundary _atomic_effect_ids _atomic_lifecycle actor_id canceled_at cancellation_reason deflect_azimuth_degrees deflect_polar_degrees defended_action_ids encounter end_time event_type id instrument_id kind location name parent_event_id parry_hand parry_motion prepared_defense_action_id ready_at resolution result shield_size_points shield_timing_points start_position start_time strategy strategy_pool success target_action_id target_id target_position threat_at_schedule type universe'.split(),
        "required": 'actor_id defended_action_ids encounter end_time event_type instrument_id kind location name parent_event_id ready_at resolution result start_time strategy success target_action_id target_id threat_at_schedule type universe'.split(),
    },
    'object.ObjectDefinition': {
        "allowed": 'cost discovery_dc hardness height hit_points is_magical length obj_type ready_profiles tags weapon_categories weight width'.split(),
        "required": 'cost discovery_dc hardness height hit_points is_magical length obj_type ready_profiles tags weapon_categories weight width'.split(),
    },
    'object.ObjectDictionary': {
        "allowed": 'object_categories objects'.split(),
        "required": 'object_categories objects'.split(),
    },
    'object.ObjectInstance': {
        "allowed": '_atomic_projectile_history _atomic_target_history _projectile_flight current front_facing geometry id name original parent_container_id spatial_state top_facing type visual_occlusion'.split(),
        "required": 'current front_facing geometry name original parent_container_id spatial_state top_facing type visual_occlusion'.split(),
    },
    'object.ObjectRegistry': {
        "allowed": 'object_instances'.split(),
        "required": 'object_instances'.split(),
    },
    'objective_reality.DeclaredObjectiveFact': {
        "allowed": 'key origin value'.split(),
        "required": 'key origin value'.split(),
    },
    'objective_reality.EpisodeFacts': {
        "allowed": 'facts'.split(),
        "required": 'facts'.split(),
    },
    'objective_reality.ObjectiveFact': {
        "allowed": 'committed_revision established key origins requesting_action_ids supporting_keys value'.split(),
        "required": 'committed_revision established key origins requesting_action_ids supporting_keys value'.split(),
    },
    'objective_reality.SubjectRealityCandidate': {
        "allowed": 'base_revision counts facts ledger_identity subject_id'.split(),
        "required": 'base_revision counts facts ledger_identity subject_id'.split(),
    },
    'observer_proposals.AccountDeliveryEffect': {
        "allowed": 'account_id recipient source_action_id target_id'.split(),
        "required": 'account_id recipient source_action_id target_id'.split(),
    },
    'location_observation.BeingLocationObservation': {
        "allowed": 'basis being_id boundary encounter_id id observer_id position source_action_id time'.split(),
        "required": 'basis being_id boundary encounter_id id observer_id position source_action_id time'.split(),
    },
    'location_observation.LastSeenLocation': {
        "allowed": 'being_id boundary observation_id observed_at observer_id position source_action_id'.split(),
        "required": 'being_id boundary observation_id observed_at observer_id position source_action_id'.split(),
    },
    'location_observation.LocationEvidenceLedger': {
        "allowed": '_observations observer_id'.split(),
        "required": '_observations observer_id'.split(),
    },
    'object_observation.ObjectObservation': {
        "allowed": 'basis boundary encounter_id id object_id observer_id position projectile_status source_action_id time'.split(),
        "required": 'basis boundary encounter_id id object_id observer_id position projectile_status source_action_id time'.split(),
    },
    'object_observation.ObjectObservationLedger': {
        "allowed": '_observations observer_id'.split(),
        "required": '_observations observer_id'.split(),
    },
    'observer_proposals.AccountsProjection': {
        "allowed": 'accounts delivery_effect_ids identity listener_ids'.split(),
        "required": 'accounts delivery_effect_ids identity'.split(),
    },
    'observer_proposals.ActionOutcomeEffect': {
        "allowed": 'action_id outcome source_action_id'.split(),
        "required": 'action_id outcome source_action_id'.split(),
    },
    'observer_proposals.BeliefAcquisitionEffect': {
        "allowed": 'acquired observation_id recipient source_action_id target_id'.split(),
        "required": 'acquired observation_id recipient source_action_id target_id'.split(),
    },
    'observer_proposals.BeliefProjection': {
        "allowed": 'auxiliary belief_history current_readings evidence identity interpretations observer_id'.split(),
        "required": 'auxiliary belief_history current_readings evidence identity interpretations observer_id'.split(),
    },
    'observer_proposals.InterpretationEffect': {
        "allowed": 'observation_id source_action_id target_id'.split(),
        "required": 'observation_id source_action_id target_id'.split(),
    },
    'observer_proposals.LocationObservationEffect': {
        "allowed": 'observation recipient source_action_id target_id'.split(),
        "required": 'observation recipient source_action_id target_id'.split(),
    },
    'observer_proposals.ObjectObservationEffect': {
        "allowed": 'observation recipient source_action_id target_id'.split(),
        "required": 'observation recipient source_action_id target_id'.split(),
    },
    'observer_proposals.LocationEvidenceProjection': {
        "allowed": 'effect_ids identity observations observer_id'.split(),
        "required": 'effect_ids identity observations observer_id'.split(),
    },
    'observer_proposals.ObjectEvidenceProjection': {
        "allowed": 'effect_ids identity observations observer_id'.split(),
        "required": 'effect_ids identity observations observer_id'.split(),
    },
    'observer_proposals.FrozenLocationEvidence': {
        "allowed": 'identity observer_id observations'.split(),
        "required": 'identity observer_id observations'.split(),
    },
    'observer_proposals.LifecycleEffect': {
        "allowed": 'action_id boundary canceled_at cancellation_reason choice_id from_queue nominal_end previous_choice_action_state source_action_id status to_queue'.split(),
        "required": 'action_id boundary canceled_at cancellation_reason choice_id from_queue nominal_end previous_choice_action_state source_action_id status to_queue'.split(),
    },
    'observer_proposals.ObjectiveUse': {
        "allowed": 'constructed consumed_by eligible_new_fact key requested_by subject_id'.split(),
        "required": 'constructed consumed_by eligible_new_fact key requested_by subject_id'.split(),
    },
    'observer_proposals.ObservationEffect': {
        "allowed": 'observation_id source_action_id target_id'.split(),
        "required": 'observation_id source_action_id target_id'.split(),
    },
    'observer_proposals.ObserverProjection': {
        "allowed": 'belief_recipient_ids heard_accounts interpretations observations observer_id'.split(),
        "required": 'belief_recipient_ids heard_accounts interpretations observations observer_id'.split(),
    },
    'observer_proposals.PostCommitNotificationIntent': {
        "allowed": 'action_id after_commit source_action_id topic'.split(),
        "required": 'action_id after_commit source_action_id topic'.split(),
    },
    'observer_proposals.RecipientIdentity': {
        "allowed": 'binding_id object_identity role'.split(),
        "required": 'object_identity role'.split(),
    },
    'observer_proposals.ReservationReleaseEffect': {
        "allowed": 'action_id after_settlement choice_id not_before_boundary object_id source_action_id'.split(),
        "required": 'action_id after_settlement choice_id not_before_boundary object_id source_action_id'.split(),
    },
    'observer_proposals.TestimonyEffect': {
        "allowed": 'account_id source_action_id target_id'.split(),
        "required": 'account_id source_action_id target_id'.split(),
    },
    'personal_history.PersonalHistory': {
        "allowed": 'being earliest known_through nondeclining_skills reality'.split(),
        "required": 'being earliest known_through nondeclining_skills reality'.split(),
    },
    'physical_fatigue.PhysicalFatigueState': {
        "allowed": 'b q'.split(),
        "required": 'b q'.split(),
    },
    'physiology_registry.PhysiologyDefinition': {
        "allowed": 'identifier model parameters parent_id'.split(),
        "required": 'identifier model parameters parent_id'.split(),
    },
    'physiology_registry.PhysiologyRegistry': {
        "allowed": '_definitions'.split(),
        "required": '_definitions'.split(),
    },
    'physiology_registry.ResolvedPhysiology': {
        "allowed": 'identifier lineage mode profile version_hash'.split(),
        "required": 'identifier lineage mode profile version_hash'.split(),
    },
    'realization.CommittedFact': {
        "allowed": 'key origin revision value'.split(),
        "required": 'key origin revision value'.split(),
    },
    'realization.Fact': {
        "allowed": 'key origin value'.split(),
        "required": 'key origin value'.split(),
    },
    'realization.FactKey': {
        "allowed": 'attribute detail entity_id time'.split(),
        "required": 'attribute detail entity_id time'.split(),
    },
    'realization.RealityLedger': {
        "allowed": '_atomic_provenance _records _revision _validators'.split(),
        "required": '_records _revision _validators'.split(),
    },
    'scheduling.PreparedSchedule': {
        "allowed": 'action_id active_object_ids actor_id crew_ids end_time initialization instrument_id parent_event_id start_time target_id'.split(),
        "required": 'action_id active_object_ids actor_id end_time initialization instrument_id parent_event_id start_time target_id'.split(),
    },
    'skill.SkillDefinition': {
        "allowed": 'is_ordinary is_progressive name'.split(),
        "required": 'is_ordinary is_progressive name'.split(),
    },
    'skill.SkillDictionary': {
        "allowed": 'skills'.split(),
        "required": 'skills'.split(),
    },
    'skill.Skills': {
        "allowed": 'skills weapon_skills'.split(),
        "required": 'skills weapon_skills'.split(),
    },
    'spatial.frame.LocalFrame': {
        "allowed": 'origin x_axis y_axis z_axis'.split(),
        "required": 'origin x_axis y_axis z_axis'.split(),
    },
    'spatial.geometry.AxisAlignedBox': {
        "allowed": 'size_x size_y size_z'.split(),
        "required": 'size_x size_y size_z'.split(),
    },
    'spatial.geometry.OrientedPanel': {
        "allowed": 'facing height_m width_m'.split(),
        "required": 'facing height_m width_m'.split(),
    },
    'spatial.geometry.Sphere': {
        "allowed": 'radius'.split(),
        "required": 'radius'.split(),
    },
    'spatial.occlusion.VisualOcclusion': {
        "allowed": 'opacity'.split(),
        "required": 'opacity'.split(),
    },
    'spatial.state.CartesianPosition': {
        "allowed": 'x y z'.split(),
        "required": 'x y z'.split(),
    },
    'spatial.state.SpatialState': {
        "allowed": 'position velocity_m_s'.split(),
        "required": 'position'.split(),
    },
    'speeds.Speed': {
        "allowed": 'speeds'.split(),
        "required": 'speeds'.split(),
    },
    'states.States': {
        "allowed": 'states'.split(),
        "required": 'states'.split(),
    },
    'statistical_group.StatisticalGroup': {
        "allowed": '_atomic_target_history _composition_reality _conditional_attributes _counts _departed_member_ids _formation_traits _incoming_beings _members _motion_attached_native_ids _realized_beings acceleration config current footprint_radius formation_time front_facing geometry id max_acceleration membership_history name original parent_container_id seed spatial_state time top_facing type velocity visual_occlusion'.split(),
        "required": '_composition_reality _conditional_attributes _counts _departed_member_ids _formation_traits _incoming_beings _members _motion_attached_native_ids _realized_beings acceleration config current footprint_radius formation_time front_facing geometry max_acceleration membership_history name original parent_container_id seed spatial_state time top_facing type velocity visual_occlusion'.split(),
    },
    'statistical_group.MembershipChange': {
        "allowed": 'action being_id category group_id time'.split(),
        "required": 'action being_id category group_id time'.split(),
    },
    'statistical_group.GroupMember': {
        "allowed": 'category household id index offset'.split(),
        "required": 'category household id index offset'.split(),
    },
    'strategy.Strategy': {
        "allowed": 'attack defense extra_damage timing'.split(),
        "required": 'attack defense extra_damage timing'.split(),
    },
    'universe.Universe': {
        "allowed": '_choice_books _reproduction_group_registry _schedule_lock _schedule_revision event_history id library name object_registry type'.split(),
        "required": '_choice_books _reproduction_group_registry _schedule_lock _schedule_revision event_history library name object_registry type'.split(),
    },
    'universe_physical_fatigue_r4.Profile': {
        "allowed": 'critical_floor critical_fresh fast_budget fast_recovery peak_curve peak_floor slow_baseline slow_depletion slow_recovery_awake slow_recovery_sleep'.split(),
        "required": 'critical_floor critical_fresh fast_budget fast_recovery peak_curve peak_floor slow_baseline slow_depletion slow_recovery_awake slow_recovery_sleep'.split(),
    },
    'weapon.WeaponDefinition': {
        "allowed": 'attacks cost discovery_dc hardness height hit_points is_magical length magic_bonus obj_type ready_profiles tags weapon_categories weapon_size weight width'.split(),
        "required": 'attacks cost discovery_dc hardness height hit_points is_magical length obj_type ready_profiles tags weapon_categories weapon_size weight width'.split(),
    },
    'weapon.WeaponDictionary': {
        "allowed": 'object_categories objects'.split(),
        "required": 'object_categories objects'.split(),
    },
    'weapon.WeaponInstance': {
        "allowed": '_atomic_projectile_history _atomic_target_history _projectile_flight current front_facing geometry id name original parent_container_id spatial_state top_facing type visual_occlusion'.split(),
        "required": 'current front_facing geometry name original parent_container_id spatial_state top_facing type visual_occlusion'.split(),
    },
    'arena_perception.ArenaPerceptionLedger': {
        "allowed": '_current _history environment observer_id'.split(),
        "required": '_current _history environment observer_id'.split(),
    },
    'arena_perception.ArenaPerceptionEvidence': {
        "allowed": 'basis boundary category entity_id name observer_id position present_state time type_key owner_id equipment_status motion_interval currently_observable visibility_boundary hex_facing posture injury_category'.split(),
        "required": 'basis boundary category entity_id name observer_id position present_state time type_key owner_id equipment_status motion_interval currently_observable visibility_boundary hex_facing posture injury_category'.split(),
    },
}

# Arena persistence closes these additional native Action/effect types with
# explicit field vocabularies. Action subclasses preserve the base Action
# fields plus their own declaration data; the other records are immutable
# constructor-shaped values. This table is data-only and never calls a class.
_ACTION_ALLOWED = set(FIELD_ADAPTERS['action.Action']['allowed'])
_ACTION_REQUIRED = set(FIELD_ADAPTERS['action.Action']['required'])
_ACTION_ADDITIONS = {
    'activities.DelayAction': ('encounter',),
    'activities.PickUpAction': ('encounter', 'map_width_cells', 'map_height_cells', 'hands', 'duration_seconds', 'effective_lift_limit_lb'),
    'activities.ReadyPreparationAction': ('encounter', 'ready_motion', 'readying_seconds', 'pole_set', 'ammunition_ids', 'nocked_ammunition_id'),
    'activities.ReadyWeaponAction': ('encounter', 'hand'),
    'activities.ShieldEquipmentAction': ('encounter', 'facing', 'hand', 'operation', 'reference_facing'),
    'activities.ShootAction': ('launcher_id', 'aim_mode', 'aim_position', 'aim_radius_m', 'aim_feature_id', 'crew_ids', 'coup_de_grace'),
    'activities.ThrowAction': ('heavy_load_reference_lb', 'elevation_degrees',
        'azimuth_degrees', 'landing_elevation_m', 'coup_de_grace'),
}
for _tag, _additions in _ACTION_ADDITIONS.items():
    optional_additions = ({'aim_mode', 'aim_position', 'aim_radius_m', 'aim_feature_id', 'crew_ids'}
        if _tag == 'activities.ShootAction' else
        {'ammunition_ids', 'nocked_ammunition_id'} if _tag == 'activities.ReadyPreparationAction' else set())
    FIELD_ADAPTERS[_tag] = {
        'allowed': sorted(_ACTION_ALLOWED | set(_additions)),
        'required': sorted(_ACTION_REQUIRED | (set(_additions) - optional_additions)),
    }
del optional_additions

_ARENA_TYPED_FIELDS = {
    'action_evaluation.DelayDefenseEffect': ('source_action_id target_id defense').split(),
    'action_evaluation.PickupEffect': ('source_action_id target_id object_id hands').split(),
    'action_evaluation.ProjectileReleaseEffect': ('source_action_id target_id release_time release_position velocity_m_s impact_time landing_position landing_elevation_m intended_target_id attack_bonus range_dc_adjustment source_moving attacker_id extra_damage damage_potential damage_penetration coup_de_grace is_missile aim_mode aim_position release_aim_position aim_radius_m accuracy_total accuracy_dc accuracy_success accuracy_outcome failure_margin miss_direction prediction_samples prediction_velocity prediction_acceleration prediction_uncertainty_m aim_feature_id accuracy_model dispersion_sigma_degrees dispersion_angle_degrees dispersion_heading_degrees underdraw_fraction dispersion_quantile_d100 underdraw_quantile_d100 sampled_launch_energy_j energy_quantile_d100').split(),
    'action_evaluation.ReadyConsumptionEffect': ('source_action_id target_id object_id ready_action_id').split(),
    'action_evaluation.ReadyPreparationEffect': ('source_action_id target_id object_id motion readying_seconds pole_set nocked_ammunition_id').split(),
    'action_evaluation.ReadyWeaponEffect': ('source_action_id target_id object_id hand').split(),
    'action_evaluation.ShieldEquipmentEffect': ('source_action_id target_id object_id hand operation facing position').split(),
    'encounter_inspection.DisarmLandingReceipt': ('source_action_id target_id owner_id actor_id boundary origin_cell landing_cell margin maximum_landing_hexes position').split(),
    'experience.ActionResolution': ('outcome skill_exercises observations').split(),
    'experience.SkillExercise': ('skill_name experience').split(),
    'melee_combat.MeleeResult': ('action_id at_time actor_id target_id instrument_id motion outcome distance actor_hp_before actor_hp_after target_hp_before target_hp_after target_armor_damage actor_armor_damage').split(),
    'throwing.ProjectileBoundaryState': ('source_action_id boundary position status impact_time source_effect_identity impact_outcome miss_direction impact_damage collision_object_id').split(),
    'throwing.ProjectileFlight': ('source_action_id release_time impact_time release_position landing_position velocity_m_s landing_elevation_m source_effect_identity status landing_recorded_at target_id attack_bonus range_dc_adjustment source_moving attacker_id extra_damage damage_potential damage_penetration impact_outcome miss_direction coup_de_grace is_missile collision_time collision_position collision_object_id collision_object_ids aim_arrival_time aim_mode aim_position release_aim_position aim_radius_m accuracy_total accuracy_dc accuracy_success accuracy_outcome failure_margin aim_miss_direction prediction_samples prediction_velocity prediction_acceleration prediction_uncertainty_m aim_feature_id accuracy_model dispersion_sigma_degrees dispersion_angle_degrees dispersion_heading_degrees underdraw_fraction dispersion_quantile_d100 underdraw_quantile_d100 sampled_launch_energy_j energy_quantile_d100 trajectory_segments collision_receipts embedded_in_target_id').split(),
}
for _tag, _fields in _ARENA_TYPED_FIELDS.items():
    optional_fields = ({'is_missile', 'collision_object_ids', 'aim_arrival_time', 'aim_mode', 'aim_position', 'release_aim_position', 'aim_radius_m', 'accuracy_total', 'accuracy_dc', 'accuracy_success', 'accuracy_outcome', 'failure_margin', 'aim_miss_direction', 'prediction_samples', 'prediction_velocity', 'prediction_acceleration', 'prediction_uncertainty_m', 'aim_feature_id', 'accuracy_model', 'dispersion_sigma_degrees', 'dispersion_angle_degrees', 'dispersion_heading_degrees', 'underdraw_fraction', 'dispersion_quantile_d100', 'underdraw_quantile_d100', 'sampled_launch_energy_j', 'energy_quantile_d100'}
        if _tag == 'throwing.ProjectileFlight' else
        {'is_missile', 'aim_mode', 'aim_position', 'release_aim_position', 'aim_radius_m', 'accuracy_total', 'accuracy_dc', 'accuracy_success', 'accuracy_outcome', 'failure_margin', 'miss_direction', 'prediction_samples', 'prediction_velocity', 'prediction_acceleration', 'prediction_uncertainty_m', 'aim_feature_id', 'accuracy_model', 'dispersion_sigma_degrees', 'dispersion_angle_degrees', 'dispersion_heading_degrees', 'underdraw_fraction', 'dispersion_quantile_d100', 'underdraw_quantile_d100', 'sampled_launch_energy_j', 'energy_quantile_d100'} if _tag == 'action_evaluation.ProjectileReleaseEffect' else
        {'nocked_ammunition_id'} if _tag == 'action_evaluation.ReadyPreparationEffect' else set())
    FIELD_ADAPTERS[_tag] = {
        'allowed': list(_fields),
        'required': [field for field in _fields
                     if field not in optional_fields],
    }
del optional_fields
del _ACTION_ALLOWED, _ACTION_REQUIRED, _ACTION_ADDITIONS, _ARENA_TYPED_FIELDS, _tag, _additions, _fields

# These Arena fields are reconstructed from authoritative saved state or
# process binding after strict Load. No other required native field may be
# omitted from a restored Arena snapshot.
ARENA_REBUILT_FIELDS = frozenset({
    ('universe.Universe', '_schedule_lock'),
    ('universe.Universe', '_reproduction_group_registry'),
    ('action_choice.ChoiceBook', 'lock'),
    ('action_choice.ChoiceBook', '_drafts'),
    ('action_choice.ChoiceBook', '_closed_drafts'),
    ('action_choice.ChoiceBook', '_tokens'),
    ('encounter.Encounter', '_transactional_mode'),
    ('encounter.Encounter', '_active_fatigue_frame'),
    ('encounter.Encounter', '_boundary_context'),
    ('encounter.Encounter', '_advancing'),
    ('encounter.Encounter', '_running'),
    ('encounter.Encounter', '_dispatching'),
    ('encounter.Encounter', '_coordinator_time'),
    ('encounter.Encounter', '_interval_start'),
    ('encounter.Encounter', '_physiology_registry'),
})

# Semantic scope certified by 5D2C3.  FIELD_ADAPTERS supplies the reviewed
# closed field vocabulary; this table adds role-specific treatment for the
# native Run/Spot dependency graph.  It deliberately does not claim closure
# for unrelated Library dictionaries or checkpoint reconstruction.
RUN_SPOT_FIELD_CLOSURE = {
    'encounter.Encounter': {
        'authoritative': ('_atomic_interval_history', '_choice_book', '_coordinator_time',
                          '_interval_start', '_native_rng_origin_state', '_physiology_registry', 'active_boundary',
                          'awareness', 'arena_activation', 'arena_activation_enabled',
                          'arena_movement_activation', 'attack_dc', '_shield_allocation_choices',
                          'being_list', 'boundary_fault', 'cancelled_action_list',
                          'difficulty_class', 'end_time', 'event_type', 'fatigue_frame_history',
                          'finished_action_list', 'id', 'initiated', 'initiation',
                          'last_fatigue_frame', 'last_processed_boundary', 'local_frame',
                          'location', 'map', 'name', 'non_being_object_list',
                          'parent_event_id', 'pending_action_list', 'start_time', 'time',
                          'universe'),
        'derived': ('type',),
        'transient': ('_active_fatigue_frame', '_advancing', '_boundary_context',
                      '_dispatching', '_running', '_transactional_mode'),
        # Post-roll Disarm landing Choices are outside the bounded Run/Spot
        # field certificate; Arena snapshots have a dedicated typed adapter.
        'out_of_scope': ('_disarm_landing_receipts',),
    },
    'universe.Universe': {
        'authoritative': ('id', 'name', 'library', 'object_registry', 'event_history',
                          '_schedule_revision', '_choice_books'),
        'derived': ('type',),
        'transient': ('_schedule_lock',),
        'out_of_scope': ('_reproduction_group_registry',),
    },
    'library.Library': {
        'authoritative': ('id', 'name', 'being_dictionary', 'skill_dictionary',
                          'object_dictionary', 'weapon_dictionary', 'armor_dictionary'),
        'derived': ('type',),
        'out_of_scope': ('action_dictionary',),
    },
    'being.BeingDictionary': {
        'authoritative': ('objects',),
        'derived': (),
        'out_of_scope': ('object_categories',),
    },
    'skill.SkillDictionary': {
        'authoritative': ('skills',),
        'derived': (),
        'entry_schema': ('exact-dict', ('is_ordinary', 'is_progressive'),
                         ('bool', 'bool')),
    },
    'being.BeingInstance': {
        'authoritative': ('id', 'name', 'original', 'current', 'parent_container_id', '_posture',
                          'top_facing', 'front_facing', 'hex_facing', 'spatial_state', 'geometry',
                          'visual_occlusion', 'possessions', 'weapons', 'strategy',
                          'physical_fatigue', 'physiology_id', 'fatigue_level',
                          'effective_fitness', 'exertion', 'size_category', 'skill_experience',
                          'skill_use_history', '_skill_practice_baselines',
                          'personal_history', '_atomic_target_history',
                          '_arena_perception_ledger', '_arena_search_object_ledger',
                          '_arena_initial_profile'),
        'derived': ('type',),
        'optional_values': {
            'spatial_state': ('null', 'spatial.SpatialState'),
            'geometry': ('null', 'spatial.geometry.Sphere',
                         'spatial.geometry.AxisAlignedBox',
                         'spatial.geometry.OrientedPanel'),
            'visual_occlusion': ('null', 'spatial.occlusion.VisualOcclusion'),
            '_atomic_target_history': ('absent-before-first-commit',
                                       'list-matching-receipts'),
            'physiology_id': ('null', 'registered PhysiologyRegistry ID'),
            'size_category': ('null', 'registered effective size category'),
            'personal_history': ('null-only-in-this-subset',),
            '_arena_perception_ledger': ('absent-for-non-Arena',
                                         'arena_perception-ledger/1'),
            '_arena_search_object_ledger': ('null-or-object-observation-ledger/1',),
            '_arena_initial_profile': ('absent-for-non-Arena',
                                       'npcgen-arena-initial-profile/1'),
        },
        'unsupported_optional': ('alignment', 'current_armor_class'),
    },
    'being.BeingDefinition': {
        'authoritative': ('obj_type', 'length', 'width', 'height', 'weight',
                          'cost', 'hardness', 'hit_points', 'is_magical',
                          'tags', 'weapon_categories', 'experience',
                          'hit_dice', 'alignment', 'armor_class',
                          'challenge_rating', 'max_speed', 'abilities',
                          'skills', 'senses', 'vulnerabilities', 'resistances',
                          'immunities', 'languages', 'psionics', 'spells',
                          'traits', 'states', 'actions', 'reactions',
                          'body_parts', 'armor_id', 'physiology_id', 'race',
                          'discovery_dc', 'ready_profiles'),
        'derived': (),
    },
    'object.ObjectDictionary': {
        'authoritative': ('objects', 'object_categories'),
        'derived': (),
    },
    'weapon.WeaponDictionary': {
        'authoritative': ('objects', 'object_categories'),
        'derived': (),
    },
    'armor.ArmorDictionary': {
        'authoritative': ('objects', 'object_categories'),
        'derived': (),
    },
    'object.ObjectDefinition': {
        'authoritative': ('obj_type', 'length', 'width', 'height', 'weight', 'cost',
                          'hardness', 'hit_points', 'is_magical', 'tags',
                          'weapon_categories', 'discovery_dc', 'ready_profiles'),
        'derived': (),
    },
    'weapon.WeaponDefinition': {
        'authoritative': ('obj_type', 'length', 'width', 'height', 'weight', 'cost',
                          'hardness', 'hit_points', 'is_magical', 'magic_bonus', 'tags',
                          'weapon_categories', 'discovery_dc', 'weapon_size', 'attacks',
                          'ready_profiles'),
        'derived': (),
    },
    'armor.ArmorDefinition': {
        'authoritative': ('obj_type', 'length', 'width', 'height', 'weight', 'cost',
                          'hardness', 'hit_points', 'is_magical', 'tags',
                          'weapon_categories', 'discovery_dc', 'defenses',
                          'armor_check_penalty', 'dexterity_check_penalty',
                          'ready_profiles'),
        'derived': (),
    },
    'object.ObjectInstance': {
        'authoritative': ('id', 'name', 'original', 'current', 'parent_container_id',
                          'top_facing', 'front_facing', 'spatial_state', 'geometry',
                          'visual_occlusion', '_atomic_target_history',
                          '_projectile_flight', '_atomic_projectile_history'),
        'derived': ('type',),
        'optional_values': {
            '_atomic_target_history': ('absent-before-first-commit', 'list-matching-receipts'),
            '_projectile_flight': ('absent-before-release', 'one-matching-flight'),
            '_atomic_projectile_history': ('absent-before-first-commit', 'list-matching-receipts'),
        },
    },
    'weapon.WeaponInstance': {
        'authoritative': ('id', 'name', 'original', 'current', 'parent_container_id',
                          'top_facing', 'front_facing', 'spatial_state', 'geometry',
                          'visual_occlusion', '_atomic_target_history',
                          '_projectile_flight', '_atomic_projectile_history'),
        'derived': ('type',),
        'optional_values': {
            '_atomic_target_history': ('absent-before-first-commit',
                                       'list-matching-receipts'),
            '_projectile_flight': ('absent-before-release', 'one-matching-flight'),
            '_atomic_projectile_history': ('absent-before-first-commit',
                                           'list-matching-receipts'),
        },
    },
    'armor.ArmorInstance': {
        'authoritative': ('id', 'name', 'original', 'current', 'parent_container_id',
                          'top_facing', 'front_facing', 'spatial_state', 'geometry',
                          'visual_occlusion', '_atomic_target_history'),
        'derived': ('type',),
        'optional_values': {'_atomic_target_history': ('absent-before-first-commit',
                                                       'list-matching-receipts')},
    },
}
