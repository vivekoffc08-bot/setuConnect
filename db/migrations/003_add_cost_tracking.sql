CREATE TABLE IF NOT EXISTS call_cost_breakdown (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    call_id UUID NOT NULL REFERENCES calls(id) ON DELETE CASCADE,
    provider VARCHAR(255) NOT NULL,
    unit_type VARCHAR(50) NOT NULL,
    input_quantity INTEGER,
    output_quantity INTEGER,
    cached_quantity INTEGER,
    rate_details JSONB,
    cost_usd DECIMAL(10, 4),
    cost_inr DECIMAL(10, 4) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_call_cost_breakdown_call_id ON call_cost_breakdown(call_id);

ALTER TABLE calls ADD COLUMN IF NOT EXISTS total_cost_inr DECIMAL(10, 4);
