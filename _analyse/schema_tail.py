# ============ ACCIDENTS & MAINTENANCE PRÉVENTIVE ============

class AccidentTransportCreate(BaseModel):
    vehicule_id: int
    conducteur_id: int
    mission_id: Optional[int] = None
    date_accident: datetime
    heure_accident: Optional[str] = None
    lieu: str
    type_accident: Optional[str] = None
    gravite: Optional[str] = None
    blesses: int = 0
    deces: int = 0
    degats_materiels: Optional[str] = None
    temoins: Optional[str] = None
    constat: Optional[str] = None
    assureur: Optional[str] = None
    numero_police: Optional[str] = None
    montant_dommages: Optional[float] = None
    notes: Optional[str] = None


class AccidentTransportUpdate(BaseModel):
    statut: Optional[str] = None
    constat: Optional[str] = None
    notes: Optional[str] = None
    montant_rembourse: Optional[float] = None
    date_clos: Optional[date] = None


class AccidentTransportResponse(BaseModel):
    id: int
    numero_accident: Optional[str] = None
    vehicule_id: Optional[int] = None
    conducteur_id: Optional[int] = None
    mission_id: Optional[int] = None
    date_accident: Optional[datetime] = None
    heure_accident: Optional[str] = None
    lieu: Optional[str] = None
    type_accident: Optional[str] = None
    gravite: Optional[str] = None
    blesses: Optional[int] = None
    deces: Optional[int] = None
    statut: Optional[str] = None
    montant_dommages: Optional[float] = None
    montant_rembourse: Optional[float] = None
    date_clos: Optional[date] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class MaintenancePreventiveCreate(BaseModel):
    vehicule_id: int
    type_maintenance: str
    kilometrage_prevu: int
    date_prevue: date
    periodicite: Optional[int] = None
    cout_estime: Optional[float] = None
    notes: Optional[str] = None


class MaintenancePreventiveUpdate(BaseModel):
    statut: Optional[str] = None
    date_effective: Optional[date] = None
    cout_reel: Optional[float] = None
    realise_par: Optional[str] = None
    notes: Optional[str] = None


class MaintenancePreventiveResponse(BaseModel):
    id: int
    vehicule_id: Optional[int] = None
    type_maintenance: Optional[str] = None
    kilometrage_prevu: Optional[int] = None
    date_prevue: Optional[date] = None
    date_effective: Optional[date] = None
    periodicite: Optional[int] = None
    statut: Optional[str] = None
    cout_estime: Optional[float] = None
    cout_reel: Optional[float] = None
    realise_par: Optional[str] = None
    notes: Optional[str] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ============ GPS & GEOFENCING ============

class PositionGPSCreate(BaseModel):
    vehicule_id: int
    conducteur_id: Optional[int] = None
    latitude: float
    longitude: float
    altitude: Optional[float] = None
    vitesse: Optional[float] = None
    direction: Optional[float] = None
    statut_moteur: Optional[str] = None
    statut_vehicule: Optional[str] = None
    kilometrage_actuel: Optional[int] = None
    niveau_carburant: Optional[int] = None
    alerte: Optional[str] = None
    horodatage: Optional[datetime] = None


class PositionGPSResponse(BaseModel):
    id: int
    vehicule_id: Optional[int] = None
    conducteur_id: Optional[int] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    altitude: Optional[float] = None
    vitesse: Optional[float] = None
    direction: Optional[float] = None
    horodatage: Optional[datetime] = None
    statut_moteur: Optional[str] = None
    statut_vehicule: Optional[str] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ZoneGeofencingCreate(BaseModel):
    nom_zone: str
    type_zone: Optional[str] = None
    description: Optional[str] = None
    latitude_centre: float
    longitude_centre: float
    rayon_metres: float
    ville: Optional[str] = None
    limite_vitesse: Optional[int] = None
    alerte_entree: Optional[bool] = True
    alerte_sortie: Optional[bool] = True


class ZoneGeofencingUpdate(BaseModel):
    nom_zone: Optional[str] = None
    type_zone: Optional[str] = None
    description: Optional[str] = None
    statut: Optional[str] = None
    limite_vitesse: Optional[int] = None


class ZoneGeofencingResponse(BaseModel):
    id: int
    nom_zone: Optional[str] = None
    type_zone: Optional[str] = None
    description: Optional[str] = None
    latitude_centre: Optional[float] = None
    longitude_centre: Optional[float] = None
    rayon: Optional[float] = None
    ville: Optional[str] = None
    limite_vitesse: Optional[int] = None
    alerte_entree: Optional[bool] = None
    alerte_sortie: Optional[bool] = None
    statut: Optional[str] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class EvenementVehiculeCreate(BaseModel):
    vehicule_id: int
    type_evenement: str
    description: Optional[str] = None
    localisation: Optional[str] = None
    operateur: Optional[str] = None
    date_evenement: Optional[datetime] = None


class EvenementVehiculeResponse(BaseModel):
    id: int
    vehicule_id: Optional[int] = None
    type_evenement: Optional[str] = None
    date_evenement: Optional[datetime] = None
    localisation: Optional[str] = None
    operateur: Optional[str] = None
    description: Optional[str] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ============ ANALYTICS AVANCÉS ============
# Réponses alignées sur ce que les endpoints calculent réellement

class CoutKmResponse(BaseModel):
    camion_id: int
    mois: int
    annee: int
    kilometres: float
    cout_total: float
    cout_par_km: float


class AnomalieCarburantResponse(BaseModel):
    vehicule_id: int
    consommation_actuelle: float
    consommation_theorique: float
    difference: float
    pourcentage_difference: float
    anomalie_detectee: bool
    niveau_alerte: str


class PerformanceSousTraitantResponse(BaseModel):
    sous_traitant_id: int
    missions_totales: int
    missions_terminees: int
    taux_completion: float
    ponctualite_moyenne: Optional[float] = None
    qualite_moyenne: Optional[float] = None
    note: float


class StatistiquesAccidentsResponse(BaseModel):
    debut_periode: date
    fin_periode: date
    accidents_totaux: int
    avec_blesses: int
    avec_deces: int
    montant_total_dommages: float
    montant_total_rembourse: float


class ComportementConducteurResponse(BaseModel):
    conducteur_id: int
    debut_periode: date
    fin_periode: date
    heures_conduite: float
    accidents: int
    missions: int
    score_comportement: float
    niveau: str
