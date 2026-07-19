# src/agents.py
from mesa import Agent
import random
from fuzzy_controller import FuzzyLogicController

class PrimateAgent(Agent):
    def __init__(self, model, unique_id, gender, max_age, genotype):
        super().__init__(unique_id, model)  # Correctly initialize the Agent
        self.age = 15  # Set initial age to 15
        self.energy = 100
        self.health = 100
        self.hunger = 0
        self.status = "alive"
        self.gender = gender
        self.num_offsprings = 0
        self.partner = None
        self.fuzzy_logic = FuzzyLogicController()  # Initialize fuzzy logic system
        self.genotype = genotype
        self.activity = ""  # Initialize activity attribute
        self.steps_taken = 0  # Track steps taken for age increment
        self.max_age = max_age  # Store the maximum age
        self.social_bonding = 0  # Represents social bonding score
        self.peer_coalition = []  # List of agents in coalition
        self.position = (0, 0)  # Initial grid location (x, y)
        self.activity_log = []  # Log of activities and movements

    def step(self, step_number):
        self.steps_taken += 1  # Increment steps taken each time step() is called

        # Increment age every 12 steps
        if self.steps_taken % 12 == 0:
            self.age += 1

        # Increment hunger each step
        self.hunger += 1
        self.adjust_health_based_on_hunger()  # Adjust health based on hunger
        self.check_status(step_number)

        # Enforce energy and health limits
        self.energy = max(0, min(100, self.energy))
        self.health = max(0, min(100, self.health))

        # Activity restrictions based on age
        if self.age < 3:
            self.activity = "Still a baby"
            return  # Offspring do not perform any activities

        if self.age < 10:
            self.activity = "Playing, resting, eating, or sleeping"
            return  # Offspring can only play, rest, eat, or sleep

        # Main activity logic
        if self.status == "alive":
            self.move_agent()  # Move agent and log position
            self.search_for_resources()
            self.perform_additional_activities()  # Additional activities for energy
            self.interact_with_other_agents()
            self.apply_social_bonding_health_benefit()  # Apply social bonding health benefit
            
            if self.gender == "female" and self.energy > 50 and self.num_offsprings < 5:
                partner = self.find_partner()
                if partner:
                    self.partner = partner
                    offspring = self.reproduce()
                    if offspring:
                        self.model.schedule.add(offspring)

            self.activity = "Searching for resources and interacting with others"

    def apply_social_bonding_health_benefit(self):
        """Apply health benefits from social bonding."""
        if self.social_bonding > 0:
            health_bonus = self.social_bonding * 2  # Example: each bond gives a health boost
            self.health = min(100, self.health + health_bonus)  # Ensure health does not exceed 100
            self.activity = "Gained health from social bonding"

    def move_agent(self):
        # Define movement direction (randomly for simplicity)
        dx = random.choice([-1, 0, 1])  # Change in x position
        dy = random.choice([-1, 0, 1])  # Change in y position

        # Update position with boundary checks
        new_x = max(0, min(self.model.width - 1, self.position[0] + dx))
        new_y = max(0, min(self.model.height - 1, self.position[1] + dy))
        self.position = (new_x, new_y)

        # Log activity
        self.activity_log.append((self.steps_taken, self.position, self.activity))

    def adjust_health_based_on_hunger(self):
        """Adjust health based on hunger levels."""
        if self.hunger > 10:
            self.health -= (self.hunger - 10) * 0.2  # Health decreases as hunger increases

    def find_partner(self):
        alive_agents = [agent for agent in self.model.schedule.agents if agent.status == "alive"]
        potential_partners = [agent for agent in alive_agents if agent.gender != self.gender]
        return random.choice(potential_partners) if potential_partners else None

    def search_for_resources(self):
        # Increase the probability of finding resources
        if self.hunger > 5:
            found_resource = random.random() < (0.5 + self.genotype["cooperativeness"] * 0.5)  # Increased success rate
            competing_agents = [agent for agent in self.model.schedule.agents if agent != self and agent.status == "alive"]
            if competing_agents:
                found_resource = found_resource and random.random() < (1 - 0.1 * len(competing_agents))

            if found_resource:
                self.energy = min(100, self.energy + 20)
                self.hunger = max(0, self.hunger - 5)  # Increase hunger reduction
                self.health = min(100, self.health + 2)  # Minor health boost
                self.activity = "Found resources"

    def perform_additional_activities(self):
        """Perform activities to increase energy."""
        if self.energy < 50:
            self.rest()
        elif self.social_bonding > 0:
            self.socialize()

    def rest(self):
        """Rest to regain energy."""
        energy_gain = 15  # Energy regained by resting
        self.energy = min(100, self.energy + energy_gain)
        self.activity = "Resting to regain energy"

    def socialize(self):
        """Socialize with other agents to regain energy."""
        social_energy_gain = 10  # Energy gained through socializing
        self.energy = min(100, self.energy + social_energy_gain)
        self.activity = "Socializing to regain energy"

    def engage_in_combat(self, opponent):
        """Engage in combat with another agent."""
        combat_result = random.random() < (self.genotype["aggressiveness"] / (self.genotype["aggressiveness"] + opponent.genotype["aggressiveness"]))
        if combat_result:  # This agent wins
            self.winner_outcome(opponent)
            self.activity = "Won a conflict"
        else:  # This agent loses
            self.loser_outcome(opponent)
            self.activity = "Lost a conflict"

    def winner_outcome(self, opponent):
        """Handle outcomes for the winning agent."""
        self.health = min(100, self.health + 10)  # Gain health for winning
        self.energy = max(0, self.energy - 5)  # Lose some energy
        self.hunger = min(100, self.hunger - 5)  # Satisfy some hunger by winning

    def loser_outcome(self, opponent):
        """Handle outcomes for the losing agent."""
        self.health = max(0, self.health - 15)  # Lose health for losing
        self.energy = max(0, self.energy - 10)  # Lose more energy for the struggle
        self.hunger += 5  # Increase hunger as a penalty for losing

    def check_status(self, step_number):
        """Check the status of the agent and update if dead."""
        if self.age > self.max_age:
            self.status = "dead"
            self.activity = f"Died at age {self.age}, step {step_number}: Reason - exceeded age limit."
        elif self.energy <= 0:
            self.status = "dead"
            self.activity = f"Died at age {self.age}, step {step_number}: Reason - energy depleted."
        elif self.health <= 0:
            self.status = "dead"
            self.activity = f"Died at age {self.age}, step {step_number}: Reason - health depleted."
        elif self.hunger >= 20:  # New condition for hunger
            self.status = "dead"
            self.activity = f"Died at age {self.age}, step {step_number}: Reason - starvation."

class ChimpanzeeAgent(PrimateAgent):
    def __init__(self, model, unique_id, gender="male", max_age=100):
        genotype = {  # Define genotype for Chimpanzee
            "aggressiveness": 0.8,
            "dominance": 0.9,
            "cooperativeness": 0.2
        }
        super().__init__(model, unique_id, gender, max_age, genotype)

    def interact_with_other_agents(self):
        self.interact_with_bonobo_agents()

    def interact_with_bonobo_agents(self):
        # Interaction restriction based on age
        if self.age < 15:
            return  # Do not interact if under 15

        alive_agents = [agent for agent in self.model.schedule.agents if agent.status == "alive"]
        bonobo_agents = [agent for agent in alive_agents if isinstance(agent, BonoboAgent)]

        if bonobo_agents:
            interactions = random.sample(bonobo_agents, k=min(2, len(bonobo_agents)))
            for agent in interactions:
                interaction_prob = self.fuzzy_logic.compute_interaction_probability(self.energy, self.health)
                if random.random() < interaction_prob:
                    self.energy = max(0, self.energy - 10)
                    self.health = max(0, self.health - 5)
                    self.social_bonding += 1  # Increase social bonding score
                    self.activity = "Interacted with bonobos"

    def reproduce(self):
        if self.partner and self.partner.status == "alive":
            offspring_genotype = self.genotype.copy()  # Copy the genotype for the offspring
            if random.random() < 0.1:
                offspring_genotype["aggressiveness"] += random.uniform(-0.1, 0.1)
                offspring_genotype["dominance"] += random.uniform(-0.1, 0.1)
                offspring_genotype["cooperativeness"] += random.uniform(-0.1, 0.1)

            offspring_gender = random.choice(["male", "female"])
            offspring = ChimpanzeeAgent(self.model, unique_id=self.model.next_id(), gender=offspring_gender, max_age=self.max_age)
            offspring.genotype = offspring_genotype

            # Set partner ID using unique_id
            offspring.partner = self.partner.unique_id

            # Set parent IDs (already saving unique_id)
            offspring.parent_male = self.unique_id if self.gender == "female" else self.partner.unique_id
            offspring.parent_female = self.unique_id if self.gender == "male" else self.partner.unique_id

            self.num_offsprings += 1
            self.energy = max(0, self.energy - 15)
            self.health = max(0, self.health - 10)
            self.activity = "Reproduced"
            return offspring
        return None

class BonoboAgent(PrimateAgent):
    def __init__(self, model, unique_id, gender="female", max_age=100):
        genotype = {  # Define genotype for Bonobo
            "aggressiveness": 0.2,
            "dominance": 0.3,
            "cooperativeness": 0.8
        }
        super().__init__(model, unique_id, gender, max_age, genotype)

    def interact_with_other_agents(self):
        self.interact_with_chimpanzee_agents()

    def interact_with_chimpanzee_agents(self):
        # Interaction restriction based on age
        if self.age < 15:
            return  # Do not interact if under 15

        alive_agents = [agent for agent in self.model.schedule.agents if agent.status == "alive"]
        chimpanzee_agents = [agent for agent in alive_agents if isinstance(agent, ChimpanzeeAgent)]

        if chimpanzee_agents:
            interactions = random.sample(chimpanzee_agents, k=min(2, len(chimpanzee_agents)))
            for agent in interactions:
                interaction_prob = self.fuzzy_logic.compute_interaction_probability(self.energy, self.health)
                if random.random() < interaction_prob:
                    self.energy = max(0, self.energy - 10)
                    self.health = max(0, self.health - 5)
                    self.social_bonding += 1  # Increase social bonding score
                    self.activity = "Interacted with chimpanzees"

    def reproduce(self):
        if self.partner and self.partner.status == "alive":
            offspring_genotype = self.genotype.copy()  # Copy the genotype for the offspring
            if random.random() < 0.1:
                offspring_genotype["aggressiveness"] += random.uniform(-0.1, 0.1)
                offspring_genotype["dominance"] += random.uniform(-0.1, 0.1)
                offspring_genotype["cooperativeness"] += random.uniform(-0.1, 0.1)

            offspring_gender = random.choice(["male", "female"])
            offspring = BonoboAgent(self.model, unique_id=self.model.next_id(), gender=offspring_gender, max_age=self.max_age)
            offspring.genotype = offspring_genotype

            # Set partner ID using unique_id
            offspring.partner = self.partner.unique_id

            # Set parent IDs (already saving unique_id)
            offspring.parent_male = self.unique_id if self.gender == "female" else self.partner.unique_id
            offspring.parent_female = self.unique_id if self.gender == "male" else self.partner.unique_id

            self.num_offsprings += 1
            self.energy = max(0, self.energy - 15)
            self.health = max(0, self.health - 10)
            self.activity = "Reproduced"
            return offspring
        return None
