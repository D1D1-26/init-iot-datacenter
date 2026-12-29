export type NodeStatus = 'NORMAL' | 'WARNING' | 'CRITICAL' | 'OFFLINE' | 'PENDING';
export type Family = 'power' | 'thermal' | 'server' | 'humidity' | 'sensor' | 'connectivity' | 'pattern';

export interface Finding {
    label: string;
    family: Family;
    severity: 'WARNING' | 'CRITICAL';
    layer: string;
    reasons: string[];
    root_cause: string;
    recommendation: string;
}

export interface Reading {
    temp_inlet_c: number | null;
    temp_outlet_c: number | null;
    humidity_inlet_rh: number | null;
    dew_point_c: number | null;
    thermal_roc_c_min: number | null;
    ac_voltage_rms: number | null;
    ac_current_rms: number | null;
    active_power_w: number | null;
    power_factor: number | null;
    ac_frequency_hz: number | null;
    energy_total_kwh: number | null;
    sensor_status: 'OK' | 'NO_RESPONSE' | 'NOT_DETECTED';
    health: { wifi_rssi_dbm?: number | null; pending_queue_files?: number | null; network_link_type?: string | null; config_rev?: number | null };
    blackout: boolean;
    anomaly_score: number | null;
    time_to_critical_min: number | null;
    model_ready: boolean;
    /** Layanan AI mati: status ini dari penjaga cadangan di server. */
    ai_down?: boolean;
    edge_anomaly_flag?: boolean | null;
    edge_alarm?: string | null;
    findings: Finding[];
}

export interface NocNode {
    node_id: string;
    name: string;
    building_id: string;
    department_room: string;
    server_tier_role: string;
    cooling_profile: string;
    is_simulated: boolean;
    is_active: boolean;
    status: NodeStatus;
    label: string | null;
    latest: Reading | null;
    sim_config: { scenario: string; params: Record<string, number> } | null;
    temp_limit_c: number;
    volt_min: number;
    volt_max: number;
    power_limit_w: number | null;
    humidity_min: number;
    humidity_max: number;
    sample_interval_s: number;
    /** null = perangkat belum pernah melaporkan pengaturannya. */
    config_synced: boolean | null;
    deletable: boolean;
    last_seen_at: string | null;
    model_trained_at: string | null;
    spark?: [number, number | null, number | null][];
}

export interface Incident {
    id: number;
    node: { node_id: string; name: string; department_room: string; is_simulated: boolean };
    type: string;
    family: Family;
    severity: 'WARNING' | 'CRITICAL';
    status: 'open' | 'acknowledged' | 'resolved';
    active: boolean;
    score: number | null;
    layer: string | null;
    root_cause: string | null;
    reasons: string[];
    recommendation: string | null;
    time_to_critical_min: number | null;
    opened_at: string;
    last_seen_at: string;
    cleared_at: string | null;
    acknowledged_at: string | null;
    acknowledged_by: string | null;
    feedback: 'valid' | 'false_alarm' | null;
    note: string | null;
    is_backfill: boolean;
}

export interface SeriesPoint {
    t: number;
    [metric: string]: number | null;
}

export interface SeriesResponse {
    range: string;
    bucket_s: number;
    from: number;
    to: number;
    series: { node_id: string; name: string; temp_limit_c: number; volt_min: number; volt_max: number; points: SeriesPoint[] }[];
}
