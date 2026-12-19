import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

def chart_city_bar(tickets_df):
    closed = tickets_df[tickets_df['resolution_hours'].notna()]
    metros = ['Bengaluru', 'Delhi', 'Hyderabad', 'Mumbai']
    df_m = closed[closed['city'].isin(metros)]
    city_means = df_m.groupby('city')['resolution_hours'].mean().reindex(metros)

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar(city_means.index, city_means.values, color='#2b5c8f')
    ax.set_title('Figure 1: Mean Ticket Resolution Time Across Metro Cities (Hours)')
    ax.set_ylabel('Mean Resolution Hours')
    ax.set_ylim(bottom=0)
    return fig

def chart_resolution_hist(tickets_df):
    closed = tickets_df[tickets_df['resolution_hours'].notna()]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.hist(closed['resolution_hours'], bins=20, color='#d95f02', edgecolor='black')
    ax.set_title('Figure 2: Distribution of Ticket Resolution Hours (206 Skewness)')
    ax.set_xlabel('Resolution Hours')
    ax.set_ylabel('Frequency')
    return fig

def chart_corr_heatmap(features_df):
    fig, ax = plt.subplots(figsize=(10, 8))
    numeric_cols = features_df.select_dtypes(include=['float64', 'int64']).columns
    corr = features_df[numeric_cols].corr()
    sns.heatmap(corr, annot=True, fmt='.2f', cmap='coolwarm', ax=ax)
    ax.set_title('Figure 3: Feature Correlation Matrix for 2388 Subscribers')
    return fig
