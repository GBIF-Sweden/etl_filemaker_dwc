import logging

import pandas as pd
from fuzzywuzzy import fuzz


def generate_occ_id_triplet(df: pd.DataFrame, collection_code_column: str = 'collectionCode') -> pd.DataFrame:
    """Generates occurrenceID from institutionCode, collectionCode, and catalogNumber."""
    df = df.copy()
    try:
        required_cols = ["institutionCode", collection_code_column, "catalogNumber"]
        if not all(col in df.columns for col in required_cols):
            missing = [col for col in required_cols if col not in df.columns]
            raise KeyError(
                f"Missing required columns for occurrenceID generation: {missing}"
            )

        has_catalog_number = (
            df["catalogNumber"].notna()
            & df["catalogNumber"].astype(str).str.strip().ne("")
        )
        df["occurrenceID"] = (
            df["institutionCode"]
            .astype(str)
            .str.cat(
                [df[collection_code_column].astype(str), df["catalogNumber"].astype(str)],
                sep=":",
            )
        ).where(has_catalog_number, pd.NA)

        cols = ["occurrenceID"] + [col for col in df.columns if col != "occurrenceID"]
        df = df[cols]
        logging.info("Successfully generated 'occurrenceID' column.")
        return df
    except Exception as e:
        logging.exception(f"An error occurred in generate_occ_id_triplet: {e}")
        raise


def generate_index_id(df: pd.DataFrame, prefix: str, use_row_num: bool = False) -> pd.DataFrame:
    """Generates id for index from prefix and catalogNumber."""
    df = df.copy()

    required_cols = ["catalogNumber"]
    if not all(col in df.columns for col in required_cols):
        missing = [col for col in required_cols if col not in df.columns]
        raise KeyError(
            f"Missing required columns for index id generation: {missing}"
        )

    suffix = (
        (df.index + 1).astype(str)
        if use_row_num
        else df["catalogNumber"].astype(str)
    )
    df["id"] = [f"{prefix}_{value}" for value in suffix]

    cols = ["id"] + [col for col in df.columns if col != "id"]
    df = df[cols]

    return df


def clean_column_sex(df: pd.DataFrame) -> pd.DataFrame:
    """Cleans the 'sex' column and adds a standardized 'sex_p' column."""
    df = df.copy()

    sex_mapping = {
        "Female": "Female",
        "female": "Female",
        "Female?": "Female",
        "female?": "Female",
        "Male": "Male",
        "male": "Male",
        "Male?": "Male",
        "male?": "Male",
        "0": "Unknown",
        "0?": "Unknown",
        "Male M": "Male",
        "male M": "Male",
        "Hermafrodit": "Hermaphrodite",
        "Hermaphrodite": "Hermaphrodite",
        "Hona": "Female",
        "hona": "Female",
        "Okänt": "Unknown",
        "Unknown": "Unknown",
        "Castrated": "Castrated",
        "-": "Unknown",
        "Indeterminate": "Unknown",
    }

    df["sex"] = df["sex"].fillna("").astype(str).str.strip()
    df["sex_p"] = df["sex"].map(sex_mapping)
    mask_unmapped = df["sex_p"].isna() & (df["sex"] != "")

    if mask_unmapped.any():
        unique_unmapped = df.loc[mask_unmapped, "sex"].unique()
        fuzzy_map = {}

        for sex_value in unique_unmapped:
            best_match = max(
                sex_mapping.keys(), key=lambda x: fuzz.ratio(sex_value.lower(), x.lower())
            )
            if fuzz.ratio(sex_value.lower(), best_match.lower()) > 60:
                fuzzy_map[sex_value] = sex_mapping[best_match]
            else:
                fuzzy_map[sex_value] = "Unknown"

        df.loc[mask_unmapped, "sex_p"] = df.loc[mask_unmapped, "sex"].map(fuzzy_map)

    df.loc[df["sex"] == "", "sex_p"] = ""
    df["sex_p"] = df["sex_p"].fillna("Unknown")

    logging.info("Cleaning column sex completed successfully.")
    return df


def clean_column_lifestage(df: pd.DataFrame, lifestage_mapping: dict = {}) -> pd.DataFrame:
    """Cleans the 'lifeStage' column and standardizes values in place."""
    df = df.copy()

    if not lifestage_mapping:
        lifestage_mapping = {
            "Adult": "adult",
            "adult": "adult",
            "Adult?": "adult",
            "Adut": "adult",
            "Embryo": "embryo",
            "Featus": "fetus",
            "Fetus": "fetus",
            "Immature": "immature",
            "Juvenil": "juvenile",
            "juvenil": "juvenile",
            "Juvenile": "juvenile",
            "Juvenile?": "juvenile",
            "Juvenlie": "juvenile",
            "Okänd": "",
            "Subadult": "subadult",
            "Subadult?": "subadult",
            "Unknown": "Unknown",
        }

    lifestage_mapping_lower = {k.lower(): v for k, v in lifestage_mapping.items()}
    df["lifeStage"] = df["lifeStage"].fillna("").astype(str).str.strip().str.lower()
    df["lifeStage_p"] = df["lifeStage"].map(lifestage_mapping_lower)
    mask_unmapped = df["lifeStage_p"].isna() & (df["lifeStage"] != "")

    if mask_unmapped.any():
        unique_unmapped = df.loc[mask_unmapped, "lifeStage"].unique()
        fuzzy_map = {}

        for lifestage_value in unique_unmapped:
            best_match = max(
                lifestage_mapping_lower.keys(), key=lambda x: fuzz.ratio(lifestage_value, x)
            )
            if fuzz.ratio(lifestage_value, best_match) > 80:
                fuzzy_map[lifestage_value] = lifestage_mapping_lower[best_match]
            else:
                fuzzy_map[lifestage_value] = ""

        df.loc[mask_unmapped, "lifeStage_p"] = df.loc[mask_unmapped, "lifeStage"].map(
            fuzzy_map
        )

    df["lifeStage_p"] = df["lifeStage_p"].fillna("")
    df["lifeStage"] = df["lifeStage_p"]
    df = df.drop(columns=["lifeStage_p"])

    logging.info("Cleaning column lifeStage completed successfully.")
    return df


def add_taxon_rank(df: pd.DataFrame,
                   taxon_rank_column: str = "taxonRank",
                   scientific_name_column: str | None = None) -> pd.DataFrame:
    """Adds a taxon rank column based on the presence of taxonomic columns."""
    df = df.copy()
    taxonomic_columns = [
        "species",
        "subgenus",
        "genus",
        "family",
        "order",
        "clazz",
        "phylum",
        "kingdom",
    ]

    df[taxon_rank_column] = ""
    if scientific_name_column:
        df[scientific_name_column] = ""

    for column in taxonomic_columns:
        if column in df.columns:
            has_value = df[column].notna() & df[column].astype(str).str.strip().ne("")
            df.loc[has_value & df[taxon_rank_column].eq(""), taxon_rank_column] = column.capitalize()
            if scientific_name_column:
                df.loc[has_value & df[scientific_name_column].eq(""), scientific_name_column] \
                    = df[column].astype(str).str.strip()

    logging.info(f"Added '{taxon_rank_column}' column.")

    return df


def add_has_image(df: pd.DataFrame, image_column: str = "associatedMedia") -> pd.DataFrame:
    """Adds a hasImage flag column if the specified image column is not empty."""
    df = df.copy()

    df["hasImage"] = df[image_column].apply(
        lambda value: True if isinstance(value, list) and len(value) > 0 else ""
    )

    return df


def generate_previous_identifications(df: pd.DataFrame) -> pd.DataFrame:
    """Generates the previousIdentifications column by combining scientificName, identifiedBy and yearIdentified."""
    df = df.copy()

    def format_identification(row: pd.Series) -> str:
        scientific_name = row["scientificName"]
        if pd.isna(scientific_name) or not str(scientific_name).strip():
            return ""

        parts = [str(scientific_name).strip()]
        identified_by = row["identifiedBy"]
        year_identified = row["yearIdentified"]

        if pd.notna(identified_by) and str(identified_by).strip():
            parts.append(str(identified_by).strip())
        if pd.notna(year_identified) and str(year_identified).strip():
            parts.append(f"[{str(year_identified).strip()}]")

        return " ".join(parts)

    df["previousIdentifications"] = df.apply(format_identification, axis=1)

    return df


def generate_kbo_associated_media(df: pd.DataFrame) -> pd.DataFrame:
    """Generates the associatedMedia column by combining image-related information."""
    df = df.copy()

    def format_associatedMedia(row: pd.Series) -> str:
        parts = [str(row["creator"]).strip(),
                 f"[{str(row["identifier"]).strip()}]"]
        return " ".join(parts)

    df["associatedMedia"] = df.apply(format_associatedMedia, axis=1)

    return df
