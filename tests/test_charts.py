import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
from charts import chart_city_bar, chart_resolution_hist, chart_corr_heatmap

def test_city_bar():
    df = pd.DataFrame({
        'city': ['Bengaluru', 'Delhi', 'Hyderabad', 'Mumbai'],
        'resolution_hours': [23.5, 25.8, 30.1, 25.8]
    })
    fig = chart_city_bar(df)
    ax = fig.axes[0]
    assert any(ch.isdigit() for ch in ax.get_title())
    assert ax.get_ylim()[0] == 0
    assert ax.get_legend() is None
    plt.close(fig)

def test_resolution_hist():
    df = pd.DataFrame({'resolution_hours': list(range(1, 30))})
    fig = chart_resolution_hist(df)
    ax = fig.axes[0]
    assert any(ch.isdigit() for ch in ax.get_title())
    assert len(ax.patches) > 5
    plt.close(fig)

def test_corr_heatmap():
    df = pd.DataFrame({'a': [1, 2, 3], 'b': [4, 5, 6]})
    fig = chart_corr_heatmap(df)
    ax = fig.axes[0]
    assert any(ch.isdigit() for ch in ax.get_title())
    plt.close(fig)
