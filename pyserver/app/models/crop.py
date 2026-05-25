import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Text, ForeignKey, Numeric
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.database import Base


class CropSpecies(Base):
    __tablename__ = "crop_species"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code = Column(String(32), unique=True, nullable=False, index=True)
    name_zh = Column(String(64), nullable=False)
    name_en = Column(String(64), nullable=True)
    category = Column(String(32), nullable=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    profiles = relationship("CropProfile", back_populates="crop_species")
    documents = relationship("KnowledgeDocument", back_populates="crop_species")


class CropProfile(Base):
    __tablename__ = "crop_profiles"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    crop_species_id = Column(UUID(as_uuid=True), ForeignKey("crop_species.id"), nullable=False)
    stage_code = Column(String(32), nullable=False, index=True)
    profile_name = Column(String(64), nullable=False)
    light_min_lux = Column(Numeric(10, 2), nullable=True)
    light_max_lux = Column(Numeric(10, 2), nullable=True)
    temp_min_c = Column(Numeric(5, 2), nullable=True)
    temp_max_c = Column(Numeric(5, 2), nullable=True)
    humidity_min_pct = Column(Numeric(5, 2), nullable=True)
    humidity_max_pct = Column(Numeric(5, 2), nullable=True)
    soil_moisture_min = Column(Numeric(10, 2), nullable=True)
    soil_moisture_max = Column(Numeric(10, 2), nullable=True)
    ec_min = Column(Numeric(10, 2), nullable=True)
    ec_max = Column(Numeric(10, 2), nullable=True)
    ph_min = Column(Numeric(5, 2), nullable=True)
    ph_max = Column(Numeric(5, 2), nullable=True)
    source_type = Column(String(16), default="default")
    created_by = Column(UUID(as_uuid=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    crop_species = relationship("CropSpecies", back_populates="profiles")


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    crop_species_id = Column(UUID(as_uuid=True), ForeignKey("crop_species.id"), nullable=True)
    title = Column(String(255), nullable=False)
    source_path = Column(String(255), nullable=True)
    source_url = Column(String(512), nullable=True)
    doc_type = Column(String(32), default="manual")
    language = Column(String(16), default="zh")
    version = Column(String(32), nullable=True)
    metadata_json = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    crop_species = relationship("CropSpecies", back_populates="documents")
    chunks = relationship("KnowledgeChunk", back_populates="document", cascade="all, delete-orphan")


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("knowledge_documents.id"), nullable=False)
    chunk_no = Column(String(16), nullable=False)
    heading = Column(String(255), nullable=True)
    content = Column(Text, nullable=False)
    normalized_text = Column(Text, nullable=True)
    metadata_json = Column(JSONB, nullable=True)
    vector_ref = Column(String(128), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    document = relationship("KnowledgeDocument", back_populates="chunks")
