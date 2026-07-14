# src/agents.py
from mesa import Agent
import random
from fuzzy_controller import FuzzyLogicController

class ChimpanzeeAgent(Agent):
    def __init__(self, model, unique_id, gender="male", max_age=100):
        super().__init__(unique_id, model)
        self.age = 15  # Set initial age to 15
        self.energy = 100
        self.health = 100
        self.hunger = 0
        self.status = "alive"
        self.gender = gender
        self.num_offsprings = 0
        self.parent_male = None
        self.parent_female = None
        self.partner = None
        self.fuzzy_logic = FuzzyLogicController()  # Initialize fuzzy logic system
        self.genotype = {  # Define genotype for Chimpanzee
            "aggressiveness": 0.8,
            "dominance": 0.9,
            "cooperativeness": 0.2
        }
        self.activity = ""  # Initialize activity attribute
        self.steps_taken = 0  # Track steps taken for age increment
        self.max_age = max_age  # Store the maximum age

    def step(self, step_number):
        self.steps_taken += 1  # Increment steps taken each time step() is called

        # Increment age every 12 steps
        if self.steps_taken % 12 == 0:
            self.age += 1

        self.hunger += 1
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
            self.search_for_resources()
            self.interact_with_bonobo_agents()
            
            if self.gender == "female" and self.energy > 50 and self.num_offsprings < 5:
                partner = self.find_partner()
                if partner:
                    self.partner = partner
                    offspring = self.reproduce()
                    if offspring:
                        self.model.schedule.add(offspring)

            self.activity = "Searching for resources and interacting with bonobos"

    def find_partner(self):
        alive_agents = [agent for agent in self.model.schedule.agents if agent.status == "alive"]
        potential_partners = [agent for agent in alive_agents if isinstance(agent, BonoboAgent) and agent.gender != self.gender]
        return random.choice(potential_partners) if potential_partners else None

    def search_for_resources(self):
        if self.hunger > 5:
            # Access cooperativeness from genotype
            found_resource = random.random() < self.genotype["cooperativeness"]
            competing_agents = [agent for agent in self.model.schedule.agents if agent != self and agent.status == "alive"]
            if competing_agents:
                found_resource = found_resource and random.random() < (1 - 0.1 * len(competing_agents))

            if found_resource:
                self.energy = min(100, self.energy + 20)
                self.hunger = max(0, self.hunger - 1)
                self.health = min(100, self.health + 2)
                self.activity = "Found resources"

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

    def check_status(self, step_number):
        if self.age > self.max_age:
            self.status = "dead"
            self.activity = f"Died at age {self.age}, step {step_number}: Reason - exceeded age limit."
        elif self.energy <= 0:
            self.status = "dead"
            self.activity = f"Died at age {self.age}, step {step_number}: Reason - energy depleted."
        elif self.health <= 0:
            self.status = "dead"
            self.activity = f"Died at age {self.age}, step {step_number}: Reason - health depleted."

class BonoboAgent(Agent):
    def __init__(self, model, unique_id, gender="female", max_age=100):
        super().__init__(unique_id, model)
        self.age = 15  # Set initial age to 15
        self.energy = 100
        self.health = 100
        self.hunger = 0
        self.status = "alive"
        self.gender = gender
        self.num_offsprings = 0
        self.parent_male = None
        self.parent_female = None
        self.partner = None
        self.fuzzy_logic = FuzzyLogicController()  # Initialize fuzzy logic system
        self.genotype = {  # Define genotype for Bonobo
            "aggressiveness": 0.2,
            "dominance": 0.3,
            "cooperativeness": 0.8
        }
        self.activity = ""  # Initialize activity attribute
        self.steps_taken = 0  # Track steps taken for age increment
        self.max_age = max_age  # Store the maximum age

    def step(self, step_number):
        self.steps_taken += 1  # Increment steps taken each time step() is called

        # Increment age every 12 steps
        if self.steps_taken % 12 == 0:
            self.age += 1

        self.hunger += 1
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
            self.search_for_resources()
            self.interact_with_chimpanzee_agents()
            
            if self.gender == "female" and self.energy > 50 and self.num_offsprings < 5:
                partner = self.find_partner()
                if partner:
                    self.partner = partner
                    offspring = self.reproduce()
                    if offspring:
                        self.model.schedule.add(offspring)

            self.activity = "Searching for resources and interacting with chimpanzees"

    def find_partner(self):
        alive_agents = [agent for agent in self.model.schedule.agents if agent.status == "alive"]
        potential_partners = [agent for agent in alive_agents if isinstance(agent, ChimpanzeeAgent) and agent.gender != self.gender]
        return random.choice(potential_partners) if potential_partners else None

    def search_for_resources(self):
        if self.hunger > 5:
            found_resource = random.random() < self.genotype["cooperativeness"]  # Access cooperativeness from genotype
            competing_agents = [agent for agent in self.model.schedule.agents if agent != self and agent.status == "alive"]
            if competing_agents:
                found_resource = found_resource and random.random() < (1 - 0.1 * len(competing_agents))

            if found_resource:
                self.energy = min(100, self.energy + 20)
                self.hunger = max(0, self.hunger - 1)
                self.health = min(100, self.health + 2)
                self.activity = "Found resources"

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

    def check_status(self, step_number):
        if self.age > self.max_age:
            self.status = "dead"
            self.activity = f"Died at age {self.age}, step {step_number}: Reason - exceeded age limit."
        elif self.energy <= 0:
            self.status = "dead"
            self.activity = f"Died at age {self.age}, step {step_number}: Reason - energy depleted."
        elif self.health <= 0:
            self.status = "dead"
            self.activity = f"Died at age {self.age}, step {step_number}: Reason - health depleted."
