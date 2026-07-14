# src/fuzzy_controller.py
import numpy as np
import skfuzzy as fuzz
from skfuzzy import control as ctrl

class FuzzyLogicController:
    def __init__(self):
        # Define fuzzy variables for energy and health
        self.energy = ctrl.Antecedent(np.arange(0, 101, 1), 'energy')
        self.health = ctrl.Antecedent(np.arange(0, 101, 1), 'health')
        self.interaction_probability = ctrl.Consequent(np.arange(0, 1.1, 0.1), 'interaction_probability')

        # Define membership functions
        self.energy['low'] = fuzz.trapmf(self.energy.universe, [0, 0, 20, 40])
        self.energy['medium'] = fuzz.trimf(self.energy.universe, [20, 50, 80])
        self.energy['high'] = fuzz.trapmf(self.energy.universe, [60, 80, 100, 100])

        self.health['low'] = fuzz.trapmf(self.health.universe, [0, 0, 20, 40])
        self.health['medium'] = fuzz.trimf(self.health.universe, [20, 50, 80])
        self.health['high'] = fuzz.trapmf(self.health.universe, [60, 80, 100, 100])

        self.interaction_probability['low'] = fuzz.trapmf(self.interaction_probability.universe, [0, 0, 0.2, 0.4])
        self.interaction_probability['medium'] = fuzz.trimf(self.interaction_probability.universe, [0.2, 0.5, 0.8])
        self.interaction_probability['high'] = fuzz.trapmf(self.interaction_probability.universe, [0.6, 0.8, 1.0, 1.0])

        # Simplified rules
        self.rule1 = ctrl.Rule(self.energy['low'] | self.health['low'], self.interaction_probability['low'])
        self.rule2 = ctrl.Rule(self.energy['medium'] | self.health['medium'], self.interaction_probability['medium'])
        self.rule3 = ctrl.Rule(self.energy['high'] & self.health['high'], self.interaction_probability['high'])

        # Create control system with simplified rules
        self.interaction_ctrl = ctrl.ControlSystem([self.rule1, self.rule2, self.rule3])
        self.interaction_sim = ctrl.ControlSystemSimulation(self.interaction_ctrl)

    def compute_interaction_probability(self, energy, health):
        """Compute interaction probability based on energy and health."""
        
        # Ensure energy and health are within bounds
        energy = max(0, min(100, energy))
        health = max(0, min(100, health))

        # Set inputs
        self.interaction_sim.input['energy'] = energy
        self.interaction_sim.input['health'] = health
        
        # Compute the output
        self.interaction_sim.compute()

        # Ensure the output is available
        if 'interaction_probability' not in self.interaction_sim.output:
            raise KeyError("Output 'interaction_probability' is not available.")

        # Print output value for verification
        # print(f"Interaction Probability: {self.interaction_sim.output['interaction_probability']}")
        
        return self.interaction_sim.output['interaction_probability']
