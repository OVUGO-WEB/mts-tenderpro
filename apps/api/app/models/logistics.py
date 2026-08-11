import uuid
from sqlalchemy import String, Text, DateTime, Date, func, ForeignKey, Boolean, Numeric, Integer, Float
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime, date
from ..database import Base

class LogisticsRoute(Base):
    """Configurable route engine — don't hard-code (§3)"""
    __tablename__ = "logistics_routes"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False)  # e.g. Johannesburg → Windhoek
    origin_country: Mapped[str] = mapped_column(String(10), nullable=False)  # NA, ZA, etc.
    origin_city: Mapped[str] = mapped_column(String(200), nullable=False)
    origin_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    destination_country: Mapped[str] = mapped_column(String(10), nullable=False)
    destination_city: Mapped[str] = mapped_column(String(200), nullable=False)
    destination_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    distance_km: Mapped[float | None] = mapped_column(Numeric(10,2), nullable=True)
    border_crossing: Mapped[str | None] = mapped_column(String(200), nullable=True)  # e.g. Noordoewer, Vioolsdrif
    transport_mode: Mapped[str] = mapped_column(String(50), default="road")  # road, air, sea, rail, courier
    lead_time_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self) -> str:
        return f"<LogisticsRoute {self.name}>"

class VehicleProfile(Base):
    """Own vehicle transport calc (§4)"""
    __tablename__ = "vehicle_profiles"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)  # e.g. Toyota Hilux 2.8
    fuel_consumption_km_l: Mapped[float | None] = mapped_column(Numeric(6,2), nullable=True)  # km/L
    fuel_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    capacity_kg: Mapped[float | None] = mapped_column(Numeric(10,2), nullable=True)
    capacity_m3: Mapped[float | None] = mapped_column(Numeric(10,2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self) -> str:
        return f"<VehicleProfile {self.name}>"

class CurrencyRate(Base):
    """Currency conversion with source/timestamp (§8)"""
    __tablename__ = "currency_rates"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    base_currency: Mapped[str] = mapped_column(String(10), nullable=False)  # ZAR
    target_currency: Mapped[str] = mapped_column(String(10), nullable=False)  # NAD
    rate: Mapped[float] = mapped_column(Numeric(12,6), nullable=False)  # 1 ZAR = X NAD
    source: Mapped[str | None] = mapped_column(String(200), nullable=True)  # Bank of Namibia, SARB, manual
    is_manual_override: Mapped[bool] = mapped_column(Boolean, default=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self) -> str:
        return f"<CurrencyRate {self.base_currency}->{self.target_currency}>"

class LandedCost(Base):
    """True landed cost per BoQ item — core §2 (§15 architecture)"""
    __tablename__ = "landed_costs"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    boq_item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("boq_items.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    tender_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True)
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("suppliers.id"), nullable=True)
    route_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("logistics_routes.id"), nullable=True)
    vehicle_profile_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("vehicle_profiles.id"), nullable=True)

    # Base costs
    base_supplier_cost: Mapped[float] = mapped_column(Numeric(15,2), nullable=False, default=0)
    base_currency: Mapped[str] = mapped_column(String(10), default="NAD")
    converted_cost_nad: Mapped[float] = mapped_column(Numeric(15,2), nullable=False, default=0)
    exchange_rate_used: Mapped[float | None] = mapped_column(Numeric(12,6), nullable=True)
    exchange_source: Mapped[str | None] = mapped_column(String(200), nullable=True)

    # Logistics breakdown (§1, §2)
    transport_cost: Mapped[float] = mapped_column(Numeric(15,2), default=0)
    fuel_cost: Mapped[float] = mapped_column(Numeric(15,2), default=0)
    border_cost: Mapped[float] = mapped_column(Numeric(15,2), default=0)
    import_cost: Mapped[float] = mapped_column(Numeric(15,2), default=0)
    handling_cost: Mapped[float] = mapped_column(Numeric(15,2), default=0)
    accommodation_cost: Mapped[float] = mapped_column(Numeric(15,2), default=0)
    insurance_cost: Mapped[float] = mapped_column(Numeric(15,2), default=0)
    other_cost: Mapped[float] = mapped_column(Numeric(15,2), default=0)
    risk_reserve: Mapped[float] = mapped_column(Numeric(15,2), default=0)
    risk_reserve_percent: Mapped[float | None] = mapped_column(Numeric(5,2), nullable=True)

    # Calculated
    true_landed_cost: Mapped[float] = mapped_column(Numeric(15,2), nullable=False, default=0)
    currency_risk_allowance: Mapped[float] = mapped_column(Numeric(15,2), default=0)

    # For audit (§7)
    calculation_method: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Numeric(5,4), nullable=True)
    date_verified: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    boq_item = relationship("BoqItem", backref="landed_cost")

    def __repr__(self) -> str:
        return f"<LandedCost boq={self.boq_item_id}>"

class RiskReserve(Base):
    """Tender Risk & Insurance Reserve layer (§9)"""
    __tablename__ = "risk_reserves"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    tender_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False)  # Currency Risk, Logistics Risk, etc.
    risk_type: Mapped[str] = mapped_column(String(100), nullable=False)  # fuel, currency, border, supplier, etc.
    calculation_type: Mapped[str] = mapped_column(String(50), default="percentage")  # fixed, percentage, weighted
    amount: Mapped[float | None] = mapped_column(Numeric(15,2), nullable=True)
    percent: Mapped[float | None] = mapped_column(Numeric(5,2), nullable=True)
    base_cost: Mapped[float | None] = mapped_column(Numeric(15,2), nullable=True)
    computed_amount: Mapped[float] = mapped_column(Numeric(15,2), nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self) -> str:
        return f"<RiskReserve {self.name}>"

class LogisticsScenario(Base):
    """Alternative Supplier Scenario (§12)"""
    __tablename__ = "logistics_scenarios"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    tender_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False)  # Scenario A - SA, Scenario B - Namibia
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("suppliers.id"), nullable=True)
    route_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("logistics_routes.id"), nullable=True)
    is_recommended: Mapped[bool] = mapped_column(Boolean, default=False)
    total_landed_cost: Mapped[float] = mapped_column(Numeric(15,2), nullable=False, default=0)
    risk_level: Mapped[str | None] = mapped_column(String(20), nullable=True)  # LOW, MEDIUM, HIGH, CRITICAL
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self) -> str:
        return f"<LogisticsScenario {self.name}>"