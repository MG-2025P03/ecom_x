# app.py
from dash import Dash, dcc, html
import pandas as pd
import os

app = Dash(__name__)

# Check if data file exists
data_file = 'data/simulation_results.csv'
if os.path.exists(data_file):
    data = pd.read_csv(data_file)
    app.layout = html.Div([
        html.H1('Agent Simulation Results'),
        dcc.Graph(
            id='energy-levels',
            figure={
                'data': [
                    {'x': data['AgentID'], 'y': data['Energy'], 'type': 'line', 'name': 'Energy Level'},
                ],
                'layout': {
                    'title': 'Agent Energy Levels Over Time'
                }
            }
        )
    ])
else:
    app.layout = html.Div([
        html.H1('Agent Simulation Results'),
        html.P('No simulation data available yet. Run the simulation first.')
    ])

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=8050)
