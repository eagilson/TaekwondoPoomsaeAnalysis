# callbacks.py
import pandas as pd
from dash.dependencies import Input, Output
from RefereeAnalysis.data_processing import compute_stats, singleeliminationgaps, compute_referee_wlt_categories
from RefereeAnalysis.charts import make_bar_chart, make_box_chart
import plotly.express as px


def register_callbacks(app, df: pd.DataFrame, raw_data_columns):
    """Register Dash callbacks for the app."""

    @app.callback(
        Output('referee-filter', 'options'),
        Input('event-filter', 'value')
    )
    def update_referee_options(selected_events):
        if not selected_events:
            return [{'label': name, 'value': name} for name in sorted(df['RefereeName'].dropna().unique())]
        filtered_df = df[df['EventName'].isin(selected_events)]
        return [{'label': name, 'value': name} for name in sorted(filtered_df['RefereeName'].dropna().unique())]

    @app.callback(
        [
            Output('stats-table', 'data'),
            Output('raw-data-table', 'data'),
            #Output('acc-diff-boxplot', 'figure'),
            #Output('pre-diff-boxplot', 'figure'),
            Output('acc-diff-bar', 'figure'),
            Output('pre-diff-bar', 'figure'),
            Output('se-acc-gap-bar', 'figure'),
            Output('se-pre-gap-bar', 'figure'),
            Output('wlt-table', 'columns'),
            Output('wlt-table', 'data'),
            Output('wlt-pie-chart', 'figure')
        ],
        [
            Input('referee-filter', 'value'),
            Input('event-filter', 'value'),
            Input('category-filter', 'value'),
            Input('belt-filter', 'value')
        ]
    )
    def update_tables_and_plots(referee, event, category, belt):
        filtered_df = df.copy()

        # Apply filters for non-WLT tabs
        if referee:
            filtered_df = filtered_df[filtered_df['RefereeName'].isin(referee)]
        if event:
            filtered_df = filtered_df[filtered_df['EventName'].isin(event)]
        if category:
            filtered_df = filtered_df[filtered_df['Event_Category'] == category]
        if belt:
            filtered_df = filtered_df[filtered_df['Belt'].isin(belt)]

        if filtered_df.empty:
            empty_fig = {'data': [], 'layout': {}}
            return [], [], empty_fig, empty_fig, empty_fig, empty_fig, [], [], empty_fig

        # ── All Rounds: Score Differences ──
        all_acc_diffs = []
        all_pre_diffs = []
        stats_df = filtered_df.groupby(['RefereeName', 'EventName', 'Event_Category']).apply(
            lambda g: compute_stats(g)[0], include_groups=False
        ).reset_index()

        for _, group in filtered_df.groupby(['RefereeName', 'EventName', 'Event_Category']):
            _, acc_diffs, pre_diffs = compute_stats(group)
            if not acc_diffs.empty:
                all_acc_diffs.extend(acc_diffs)
            if not pre_diffs.empty:
                all_pre_diffs.extend(pre_diffs)

        all_acc_diffs = pd.Series(all_acc_diffs)
        all_pre_diffs = pd.Series(all_pre_diffs)

        # Round stats
        numeric_cols = ['Correlation', 'Presentation_Diff_SD', 'Accuracy_Diff_SD',
                        'Presentation_Diff_Mean', 'Accuracy_Diff_Mean']
        stats_df[numeric_cols] = stats_df[numeric_cols].round(3).fillna('-')

        # Box & Bar (All Rounds)
        acc_bar = make_bar_chart(all_acc_diffs, 'Accuracy Difference Distribution', '#1f77b4', 0.03)
        pre_bar = make_bar_chart(all_pre_diffs, 'Presentation Difference Distribution', '#ff7f0e', 0.03)

        # Raw data
        raw_data_cols = [col['id'] for col in raw_data_columns]
        raw_data = filtered_df[raw_data_cols].copy()

        # ── Single Elimination: Aggregate Gaps (A, B, T) ──
        gap_df = singleeliminationgaps(filtered_df)

        # Safe extraction: only use columns that exist
        acc_gap_cols = [col for col in ['Accuracy_A_Gap', 'Accuracy_B_Gap', 'Accuracy_T_Gap'] if col in gap_df.columns]
        pre_gap_cols = [col for col in ['Presentation_A_Gap', 'Presentation_B_Gap', 'Presentation_T_Gap'] if col in gap_df.columns]

        # Default to empty series if no columns
        acc_gaps_series = pd.concat([gap_df[col] for col in acc_gap_cols], ignore_index=True) if acc_gap_cols else pd.Series()
        pre_gaps_series = pd.concat([gap_df[col] for col in pre_gap_cols], ignore_index=True) if pre_gap_cols else pd.Series()

        se_acc_gap_bar = make_bar_chart(
            acc_gaps_series,
            'Single Elimination: Accuracy Gap Distribution',
            '#1f77b4'
        )

        se_pre_gap_bar = make_bar_chart(
            pre_gaps_series,
            'Single Elimination: Presentation Gap Distribution',
            '#ff7f0e'
        )

        # ── Referee WLT Buckets ──
        # Compute on base filters only (event / category / belt) so full 5-referee panels are available
        base_df = df.copy()
        if event:
            base_df = base_df[base_df['EventName'].isin(event)]
        if category:
            base_df = base_df[base_df['Event_Category'] == category]
        if belt:
            base_df = base_df[base_df['Belt'].isin(belt)]

        pct_df, overall_outcomes, raw_df = compute_referee_wlt_categories(base_df)

        # Apply referee filter only to the table and to the pie when referees are selected
        display_df = pct_df.copy()
        if referee and not display_df.empty:
            display_df = display_df[display_df['RefereeName'].isin(referee)]

        if display_df.empty:
            wlt_columns = []
            wlt_data = []
        else:
            wlt_columns = [{'name': c, 'id': c} for c in display_df.columns]
            wlt_data = display_df.to_dict('records')

        # Pie chart
        if referee and not raw_df.empty:
            # Filtered pie: aggregate the outcome+bucket categories for the selected referee(s)
            ref_raw = raw_df[raw_df['RefereeName'].isin(referee)]
            if ref_raw.empty:
                wlt_fig = {
                    'data': [],
                    'layout': {'title': 'No matches for the selected referee(s)'}
                }
            else:
                cat_cols = [c for c in ref_raw.columns if c not in ('RefereeName', 'Total Matches')]
                totals = ref_raw[cat_cols].sum()
                totals = totals[totals > 0]
                if totals.empty:
                    wlt_fig = {
                        'data': [],
                        'layout': {'title': 'No non-zero category counts for the selected referee(s)'}
                    }
                else:
                    pie_df = totals.reset_index()
                    pie_df.columns = ['Category', 'Count']
                    title = 'W-L-T + Bucket for selected referee(s)'
                    if len(referee) == 1:
                        title = f'W-L-T + Bucket for {referee[0]}'
                    wlt_fig = px.pie(
                        pie_df,
                        names='Category',
                        values='Count',
                        title=title,
                        height=500
                    )
                    wlt_fig.update_traces(textposition='inside', textinfo='percent+label')
                    wlt_fig.update_layout(legend_title_text='Outcome + Bucket')
        else:
            # No referee filter: overall W-L-T outcomes
            if overall_outcomes.empty or overall_outcomes.sum() == 0:
                wlt_fig = {
                    'data': [],
                    'layout': {'title': 'No Single-Elimination matches with a full panel of 5 for the selected filters'}
                }
            else:
                pie_df = overall_outcomes.reset_index()
                pie_df.columns = ['Outcome', 'Count']
                wlt_fig = px.pie(
                    pie_df,
                    names='Outcome',
                    values='Count',
                    title='Overall Single Elimination W-L-T Outcome Distribution (full 5-referee panels)',
                    height=500
                )
                wlt_fig.update_traces(textposition='inside', textinfo='percent+label')
                wlt_fig.update_layout(legend_title_text='W-L-T')

        return (
            stats_df.to_dict('records'),
            raw_data.to_dict('records'),
            acc_bar,
            pre_bar,
            se_acc_gap_bar,
            se_pre_gap_bar,
            wlt_columns,
            wlt_data,
            wlt_fig
        )
