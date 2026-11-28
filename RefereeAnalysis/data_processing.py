# data_processing.py
import pandas as pd
import numpy as np
from collections import defaultdict


def compute_stats(group):
    """
    Computes the summary statistics for each Referee, Tournament, and Event combination.    
    """
    # Initialize lists for valid differences
    pre_diffs = []
    acc_diffs = []
    
    # Filter rows for each form based on valid FormName and non -1 scores
    forms = ['A', 'B', 'T']
    for form in forms:
        if (f'FormName_{form}' in group.columns and 
            f'Accuracy_{form}' in group.columns and 
            f'Presentation_{form}' in group.columns):
            valid_rows = group[
                (group[f'FormName_{form}'].notna()) & 
                (group[f'FormName_{form}'] != 'None') & 
                (group[f'FormName_{form}'] != '') & 
                (group[f'Accuracy_{form}'] != -1) & 
                (group[f'Presentation_{form}'] != -1)
            ]
            if not valid_rows.empty:
                if f'Pre_Diff_{form}' in valid_rows.columns:
                    pre_diff = valid_rows[f'Pre_Diff_{form}']
                    if not pre_diff.empty and pre_diff.notna().any():
                        pre_diffs.extend(pre_diff[pre_diff.notna()])
                if f'Acc_Diff_{form}' in valid_rows.columns:
                    acc_diff = valid_rows[f'Acc_Diff_{form}']
                    if not acc_diff.empty and acc_diff.notna().any():
                        acc_diffs.extend(acc_diff[acc_diff.notna()])
    
    pre_diffs = pd.Series(pre_diffs)
    acc_diffs = pd.Series(acc_diffs)
    
    stats = {
        'Athletes': group['Performance_ID'].nunique(),
        'Presentation_Diff_SD': pre_diffs.std() if not pre_diffs.empty else np.nan,
        'Accuracy_Diff_SD': acc_diffs.std() if not acc_diffs.empty else np.nan,
        'Presentation_Diff_Mean': pre_diffs.mean() if not pre_diffs.empty else np.nan,
        'Accuracy_Diff_Mean': acc_diffs.mean() if not acc_diffs.empty else np.nan,
    }
    valid_rows = group[['Referee_Placement_Normalized', 'Placement_Normalized']].dropna()
    if len(valid_rows) > 1 and valid_rows['Referee_Placement_Normalized'].std() > 0 and valid_rows['Placement_Normalized'].std() > 0:
        stats['Correlation'] = valid_rows['Referee_Placement_Normalized'].corr(valid_rows['Placement_Normalized'])
    else:
        stats['Correlation'] = np.nan
    return pd.Series(stats), acc_diffs, pre_diffs


def singleeliminationgaps(df: pd.DataFrame) -> pd.DataFrame:
    """
    Creates a DataFrame of referee-specific score component gaps for single-elimination matches.
    
    Excludes match only if ALL forms (A, B, T) have Presentation < 1.5 for at least one athlete.
    Keeps match if ANY form has both athletes >= 1.5.
    """
    se_df = df[df['Round_ID'] >= 9].copy()
    if se_df.empty:
        return pd.DataFrame()

    # === ADD COMBINED SCORES ===
    forms = ['A', 'B', 'T']
    for form in forms:
        acc_col = f'Accuracy_{form}'
        pre_col = f'Presentation_{form}'
        score_col = f'Referee_Form_{form}_Score'
        if acc_col in se_df.columns and pre_col in se_df.columns:
            se_df[score_col] = se_df[acc_col] + se_df[pre_col]
            se_df.loc[se_df[acc_col] == -1, score_col] = np.nan
            se_df.loc[se_df[pre_col] == -1, score_col] = np.nan
        else:
            se_df[score_col] = np.nan

    components = [
        'Accuracy_A', 'Presentation_A',
        'Accuracy_B', 'Presentation_B',
        'Accuracy_T', 'Presentation_T',
        'Acc_Avg_A', 'Pre_Avg_A',
        'Acc_Avg_B', 'Pre_Avg_B',
        'Acc_Avg_T', 'Pre_Avg_T',
        'Referee_Score', 'FinalScore',
        'Referee_Form_A_Score', 'Referee_Form_B_Score', 'Referee_Form_T_Score'
    ]

    gap_rows = []
    group_keys = ['EventName', 'Division', 'Gender', 'Category', 'Round', 'RefereeName', 'Round_ID']

    for group_key, group in se_df.groupby(group_keys):
        if len(group) < 2:
            continue

        round_id = group['Round_ID'].iloc[0]
        round_size = 2 ** (7 - (round_id - 9))
        target_sum = round_size + 1

        processed = set()
        for i, row1 in group.iterrows():
            if i in processed:
                continue
            order1 = row1['OrderOfPerform']
            if pd.isna(order1):
                continue

            match = group[
                (group['OrderOfPerform'] == target_sum - order1) &
                (group.index != i)
            ]
            if match.empty:
                continue

            row2 = match.iloc[0]
            processed.add(i)
            processed.add(row2.name)

            # Keep match if ANY form has both athletes >= 1.5
            keep_match = False
            for form in forms:
                pre_col = f'Presentation_{form}'
                if pre_col not in row1 or pre_col not in row2:
                    continue  # Skip if column missing
                p1 = row1[pre_col]
                p2 = row2[pre_col]
                if pd.notna(p1) and pd.notna(p2) and p1 >= 1.5 and p2 >= 1.5:
                    keep_match = True
                    break  # One good form → keep entire match

            if not keep_match:
                continue  # Skip match only if ALL forms fail

            # Determine winner/loser for the Poomsae, not overall
            total1 = row1.get(f'Acc_Avg_{form}', np.nan) + row1.get(f'Pre_Avg_{form}', np.nan)
            total2 = row2.get(f'Acc_Avg_{form}', np.nan) + row2.get(f'Pre_Avg_{form}', np.nan)

            if pd.notna(total1) and pd.notna(total2):
                if total1 >= total2:
                    winner, loser = row1, row2
                else:
                    winner, loser = row2, row1
            else:
                score1 = row1.get('Referee_Score', -np.inf)
                score2 = row2.get('Referee_Score', -np.inf)
                if score1 >= score2:
                    winner, loser = row1, row2
                else:
                    winner, loser = row2, row1

            # Compute absolute gaps
            gaps = {}
            for comp in components:
                val1 = winner.get(comp, np.nan)
                val2 = loser.get(comp, np.nan)
                if pd.notna(val1) and pd.notna(val2) and val1 != -1 and val2 != -1:
                    gaps[f'{comp}_Gap'] = val1 - val2
                    # need to change
                else:
                    gaps[f'{comp}_Gap'] = np.nan

            gap_row = {
                **dict(zip(group_keys, group_key)),
                'Performance_ID_Winner': winner['Performance_ID'],
                'Performance_ID_Loser': loser['Performance_ID'],
                'OrderOfPerform_Winner': winner['OrderOfPerform'],
                'OrderOfPerform_Loser': loser['OrderOfPerform'],
                'Referee_Placement_Winner': winner.get('Referee_Placement', np.nan),
                'Referee_Placement_Loser': loser.get('Referee_Placement', np.nan),
            }
            gap_row.update(gaps)
            gap_rows.append(gap_row)

    if not gap_rows:
        return pd.DataFrame()

    gap_df = pd.DataFrame(gap_rows)
    meta_cols = [
        'EventName', 'Division', 'Gender', 'Category', 'Round', 'RefereeName', 'Round_ID',
        'Performance_ID_Winner', 'Performance_ID_Loser',
        'OrderOfPerform_Winner', 'OrderOfPerform_Loser',
        'Referee_Placement_Winner', 'Referee_Placement_Loser'
    ]
    gap_cols = sorted([col for col in gap_df.columns if col not in meta_cols])
    return gap_df[meta_cols + gap_cols]


def poomsaemajors(df: pd.DataFrame) -> pd.DataFrame:
    """Augments the df with the number of majors."""
    major_df = df.copy()
    major_df['Major_Count'] = np.nan
    major_df['Major_Diff'] = np.nan
    return major_df


def compute_referee_wlt_categories(df: pd.DataFrame):
    """
    Per-referee percentages of Single-Elimination matches broken down by
    W-L-T outcome category AND the bucket the referee themselves occupied
    (Win = agreed with final winner, Loss = disagreed, Tie = voted tie).

    Counts all score rows even if RefereeName is missing (uses placeholder for panel size).
    Only matches with exactly 5 valid votes are included.
    Returns (per_referee_pct_df, overall_outcome_counts, per_referee_raw_df).
    overall_outcome_counts is a Series of match counts by outcome string (e.g. "5-0-0").
    per_referee_raw_df has the same structure as the percentage df but with raw counts.
    Named referees only appear in the per-referee tables.
    """
    empty_df = pd.DataFrame()
    empty_overall = pd.Series(dtype=int)
    if df is None or df.empty:
        return empty_df, empty_overall, empty_df

    se_df = df[df["Round_ID"] >= 9].copy()
    if se_df.empty:
        return empty_df, empty_overall, empty_df

    required = [
        "EventName", "Division", "Gender", "Category", "Round_ID", "OrderOfPerform",
        "Performance_ID", "RefereeName",
        "Accuracy_A", "Presentation_A", "Accuracy_B", "Presentation_B",
        "Accuracy_T", "Presentation_T",
        "Form_Score_AB", "Presentation_Total", "Full_Score",
        "TieBreaker_Score", "TieBreaker_Total", "Acc_Avg_T", "Pre_Avg_T",
    ]
    missing = [c for c in required if c not in se_df.columns]
    if missing:
        print(f"Missing columns for WLT analysis: {missing}")
        return empty_df, empty_overall, empty_df

    def compute_ref_vote(chung_row, hong_row):
        """1 = Chung, 0 = Hong, 2 = Tie  (identical logic to SingleEliminationConsistency)."""
        score_a = (chung_row["Accuracy_A"] + chung_row["Presentation_A"]
                   + chung_row["Accuracy_B"] + chung_row["Presentation_B"])
        score_b = (hong_row["Accuracy_A"] + hong_row["Presentation_A"]
                   + hong_row["Accuracy_B"] + hong_row["Presentation_B"])
        if pd.isna(score_a) or pd.isna(score_b):
            return 2
        if score_a > score_b:
            return 1
        if score_a < score_b:
            return 0
        # Presentation tie-break
        pres_a = chung_row["Presentation_A"] + chung_row["Presentation_B"]
        pres_b = hong_row["Presentation_A"] + hong_row["Presentation_B"]
        if pres_a > pres_b:
            return 1
        if pres_a < pres_b:
            return 0
        # Tie-breaker form
        if chung_row.get("TieBreaker_Score", -1) > -1:
            tie_a = chung_row.get("Accuracy_T", 0) + chung_row.get("Presentation_T", 0)
            tie_b = hong_row.get("Accuracy_T", 0) + hong_row.get("Presentation_T", 0)
            if tie_a > tie_b:
                return 1
            if tie_a < tie_b:
                return 0
        return 2

    def compute_final_result(chung_row, hong_row):
        """Same multi-step final-result logic as SingleEliminationConsistency."""
        score_a, score_b = chung_row["Form_Score_AB"], hong_row["Form_Score_AB"]
        if score_a > score_b:
            return 1
        if score_a < score_b:
            return 0
        pres_a, pres_b = chung_row["Presentation_Total"], hong_row["Presentation_Total"]
        if pres_a > pres_b:
            return 1
        if pres_a < pres_b:
            return 0
        full_a, full_b = chung_row["Full_Score"], hong_row["Full_Score"]
        if full_a > full_b:
            return 1
        if full_a < full_b:
            return 0
        if chung_row.get("TieBreaker_Score", -1) > -1:
            tie_a = chung_row.get("Acc_Avg_T", 0) + chung_row.get("Pre_Avg_T", 0)
            tie_b = hong_row.get("Acc_Avg_T", 0) + hong_row.get("Pre_Avg_T", 0)
            if tie_a > tie_b:
                return 1
            if tie_a < tie_b:
                return 0
        tta, ttb = chung_row.get("TieBreaker_Total", 0), hong_row.get("TieBreaker_Total", 0)
        if tta > ttb:
            return 1
        if tta < ttb:
            return 0
        return 0

    referee_counts = defaultdict(lambda: defaultdict(int))
    overall_outcomes = defaultdict(int)

    group_keys = ["EventName", "Division", "Gender", "Category", "Round_ID"]
    for _, group in se_df.groupby(group_keys):
        round_id = group["Round_ID"].iloc[0]
        round_size = 2 ** (7 - (round_id - 9))
        target_sum = round_size + 1

        perfs = group.drop_duplicates(subset=["Performance_ID"]).set_index("Performance_ID")
        processed = set()

        for pid_a, row_a in perfs.iterrows():
            if pid_a in processed:
                continue
            order_a = row_a["OrderOfPerform"]
            if pd.isna(order_a):
                continue
            order_b = target_sum - order_a
            match = perfs[perfs["OrderOfPerform"] == order_b]
            if match.empty:
                continue
            pid_b = match.index[0]
            if pid_a == pid_b or pid_b in processed:
                continue
            processed.update([pid_a, pid_b])

            if order_a % 2 == 1:
                chung_pid, hong_pid = pid_a, pid_b
            else:
                chung_pid, hong_pid = pid_b, pid_a

            chung_base = perfs.loc[chung_pid]
            hong_base = perfs.loc[hong_pid]
            final_result = compute_final_result(chung_base, hong_base)

            pair_rows = group[group["Performance_ID"].isin([chung_pid, hong_pid])]
            # Group by RefereeName; missing names get a unique placeholder so votes are still counted
            pair_rows = pair_rows.copy()
            pair_rows["RefKey"] = pair_rows["RefereeName"].fillna("").astype(str)
            pair_rows.loc[pair_rows["RefKey"].isin(["", "nan", "None", "NaN"]), "RefKey"] = pair_rows.index.astype(str)

            ref_votes = {}
            named_refs = {}
            for ref_key, ref_group in pair_rows.groupby("RefKey"):
                c_ref = ref_group[ref_group["Performance_ID"] == chung_pid]
                h_ref = ref_group[ref_group["Performance_ID"] == hong_pid]
                if c_ref.empty or h_ref.empty:
                    continue
                vote = compute_ref_vote(c_ref.iloc[0], h_ref.iloc[0])
                ref_votes[ref_key] = vote
                # Track real names only
                real_name = c_ref.iloc[0]["RefereeName"]
                if pd.notna(real_name) and str(real_name).strip() not in ("", "nan", "None"):
                    named_refs[str(real_name).strip()] = vote

            # Only keep matches with a full panel of exactly 5 votes
            if len(ref_votes) != 5:
                continue

            votes = list(ref_votes.values())
            agree = sum(v == final_result for v in votes)
            disagree = sum(v == (1 - final_result) for v in votes)
            ties = sum(v == 2 for v in votes)
            if agree + disagree + ties != 5:
                continue
            outcome = f"{agree}-{disagree}-{ties}"
            overall_outcomes[outcome] += 1

            # Attribute only to named referees
            for ref_name, vote in named_refs.items():
                if vote == final_result:
                    bucket = "Win"
                elif vote == (1 - final_result):
                    bucket = "Loss"
                else:
                    bucket = "Tie"
                cat = f"{outcome} {bucket}"
                referee_counts[ref_name][cat] += 1
                referee_counts[ref_name]["Total Matches"] += 1

    if not referee_counts and not overall_outcomes:
        return empty_df, empty_overall, empty_df

    all_cats = set()
    for c in referee_counts.values():
        all_cats.update(c.keys())
    all_cats.discard("Total Matches")

    # Preferred order: high-agreement first, then by bucket Win/Loss/Tie
    def sort_key(cat):
        try:
            base, bucket = cat.rsplit(" ", 1)
            parts = base.split("-")
            a, d, t = int(parts[0]), int(parts[1]), int(parts[2])
            bucket_order = {"Win": 0, "Loss": 1, "Tie": 2}.get(bucket, 3)
            return (-a, -d, -t, bucket_order, cat)
        except Exception:
            return (0, 0, 0, 9, cat)

    ordered_cats = sorted(all_cats, key=sort_key)

    pct_rows = []
    raw_rows = []
    for ref, counts in referee_counts.items():
        total = counts.get("Total Matches", 0)
        pct_row = {"RefereeName": ref, "Total Matches": total}
        raw_row = {"RefereeName": ref, "Total Matches": total}
        for cat in ordered_cats:
            raw = counts.get(cat, 0)
            pct = round(100.0 * raw / total, 1) if total > 0 else 0.0
            pct_row[cat] = pct
            raw_row[cat] = raw
        pct_rows.append(pct_row)
        raw_rows.append(raw_row)

    pct_df = pd.DataFrame(pct_rows).sort_values("RefereeName").reset_index(drop=True) if pct_rows else empty_df
    raw_df = pd.DataFrame(raw_rows).sort_values("RefereeName").reset_index(drop=True) if raw_rows else empty_df
    overall_series = pd.Series(overall_outcomes).sort_values(ascending=False) if overall_outcomes else empty_overall
    return pct_df, overall_series, raw_df
