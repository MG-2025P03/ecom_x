from mesa import Agent
import random
from fuzzy_controller import FuzzyLogicController
from animals import Prey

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
        
        # New condition to rest, play, and socialize if energy > 85 and hunger <= 20
        if self.hunger <= 10:
            self.rest()  # Resting to regain energy
            self.activity = "Resting, playing, and socializing due to high energy and low hunger"
            return  # Skip the hunting and resource searching logic

        # Main activity logic
        if self.status == "alive":
            self.move_agent()  # Move agent and log position
            self.search_for_resources()
            self.perform_additional_activities()  # Additional activities for energy
            self.interact_with_other_agents()
            self.apply_social_bonding_health_benefit()  # Apply social bonding health benefit
            
            # Handle reproduction for females
            if self.gender == "female" and self.energy > 50 and self.num_offsprings < 5:
                partner = self.find_partner()
                if partner:
                    self.partner = partner
                    offspring = self.reproduce()
                    if offspring:
                        self.model.schedule.add(offspring)

            self.activity = "Searching for resources and interacting with others"

        # Log activity with genome information
        self.log_activity(step_number)

    def log_activity(self, step_number):
        """Log the current activity along with genome information."""
        activity_entry = {
            "Step": step_number,
            "Agent_ID": self.unique_id,
            "Activity": self.activity,
            "Age": self.age,
            "Gender": self.gender,
            "Health": self.health,
            "Energy": self.energy,
            "Hunger": self.hunger,
            "Position": self.position,
            "Genome": self.genotype  # Save the genome information
        }
        self.activity_log.append(activity_entry)

    def apply_social_bonding_health_benefit(self):
        """Apply health benefits from social bonding."""
        if self.social_bonding > 0:
            health_bonus = self.social_bonding * 2  # Example: each bond gives a health boost
            self.health = min(100, self.health + health_bonus)  # Ensure health does not exceed 100
            self.activity = "Gained health from social bonding"

    def move_agent(self):
        # Define movement direction (randomly for simplicity)
        if self.age < 15:  # For offspring below age 15
            if self.partner and self.partner.status == "alive":
                self.position = self.partner.position  # Stay with the partner
        else:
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
        """Find a potential partner among living primate agents."""
        alive_agents = [agent for agent in self.model.schedule.agents if agent.status == "alive" and isinstance(agent, PrimateAgent)]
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
        # Gain food from the loser
        food_energy = 40  # Energy gained from consuming the loser
        food_health = 20   # Health gained from consuming the loser
        food_hunger_reduction = 30  # Hunger reduced from consuming the loser

        self.health = min(100, self.health + food_health)  # Gain health for winning
        self.energy = min(100, self.energy + food_energy)  # Gain energy from food
        self.hunger = max(0, self.hunger - food_hunger_reduction)  # Reduce hunger from eating
        self.activity = "Gained energy and health from eating opponent"

    def loser_outcome(self, opponent):
        """Handle outcomes for the losing agent."""
        self.health = max(0, self.health - 15)  # Loser loses health
        self.energy = max(0, self.energy - 10)  # Loser loses more energy for the struggle
        self.hunger += 5  # Increase hunger as a penalty for losing
        self.status = "dead"  # Loser dies
        self.activity = "Died in combat"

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

    def avoid_chimpanzee(self, nearby_agents):
        """Avoid getting near chimpanzees."""
        for agent in nearby_agents:
            if isinstance(agent, ChimpanzeeAgent):
                distance = self.get_distance(agent)
                if distance < 2:  # Avoid within 2 grid steps
                    self.move_away(agent)

    def get_distance(self, other_agent):
        """Calculate the distance to another agent."""
        return ((self.position[0] - other_agent.position[0]) ** 2 + (self.position[1] - other_agent.position[1]) ** 2) ** 0.5

    def move_away(self, agent):
        """Move away from a nearby agent."""
        dx = self.position[0] - agent.position[0]
        dy = self.position[1] - agent.position[1]

        # Normalize the distance to stay within bounds
        distance = (dx ** 2 + dy ** 2) ** 0.5
        if distance > 0:
            dx /= distance
            dy /= distance

        # Move away by a step
        new_x = max(0, min(self.model.width - 1, self.position[0] + int(dx) * 2))  # Move 2 steps away
        new_y = max(0, min(self.model.height - 1, self.position[1] + int(dy) * 2))
        self.position = (new_x, new_y)

    def form_hunting_party(self):
        """Form a hunting party with nearby agents."""
        # Prevent forming a hunting party if hunger < 10
        if self.hunger < 15:
            return []  # No hunting party formed

        nearby_agents = [agent for agent in self.model.schedule.agents if agent.status == "alive" and agent != self]
        hunting_party = random.sample(nearby_agents, k=random.randint(3, 8))  # Minimum 3, maximum 8 agents
        return hunting_party

    def hunt_prey(self):
        """Hunt prey as a group."""
        if self.hunger < 15:
            self.activity = "Not hungry enough to hunt"
            return  # Do not hunt if hunger is below threshold

        hunting_party = self.form_hunting_party()
        prey_detected = [agent for agent in self.model.schedule.agents if isinstance(agent, Prey) and agent.status == "alive"]
        
        if prey_detected:
            prey = random.choice(prey_detected)  # Choose a random prey to hunt
            self.envelop_prey(prey, hunting_party)

    def envelop_prey(self, prey, hunting_party):
        """Implement a strategy to envelop or trap the prey."""
        # Determine the area around the prey to trap it
        prey_x, prey_y = prey.position
        for agent in hunting_party:
            # Move towards the prey's position
            if agent.position[0] < prey_x:
                agent.position = (agent.position[0] + 1, agent.position[1])
            elif agent.position[0] > prey_x:
                agent.position = (agent.position[0] - 1, agent.position[1])
            
            if agent.position[1] < prey_y:
                agent.position = (agent.position[0], agent.position[1] + 1)
            elif agent.position[1] > prey_y:
                agent.position = (agent.position[0], agent.position[1] - 1)

        # Check if prey is trapped
        if all(abs(agent.position[0] - prey_x) <= 1 and abs(agent.position[1] - prey_y) <= 1 for agent in hunting_party):
            self.successful_hunt(prey, hunting_party)

    def successful_hunt(self, prey, hunting_party):
        """Handle the successful hunt outcome."""
        for agent in hunting_party:
            agent.energy += 20  # Increase energy for each member of the hunting party
            agent.hunger = max(0, agent.hunger - 10)  # Reduce hunger

        prey.status = "dead"  # The prey is now dead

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

        # Avoid getting near bonobos
        self.avoid_bonobo(bonobo_agents)

        if bonobo_agents:
            interactions = random.sample(bonobo_agents, k=min(2, len(bonobo_agents)))
            for agent in interactions:
                interaction_prob = self.fuzzy_logic.compute_interaction_probability(self.energy, self.health)
                if random.random() < interaction_prob:
                    self.energy = max(0, self.energy - 10)
                    self.health = max(0, self.health - 5)
                    self.social_bonding += 1  # Increase social bonding score
                    self.activity = "Interacted with bonobos"

    def avoid_bonobo(self, nearby_agents):
        """Avoid getting near bonobos."""
        for agent in nearby_agents:
            if isinstance(agent, BonoboAgent):
                distance = self.get_distance(agent)
                if distance < 2:  # Avoid within 2 grid steps
                    self.move_away(agent)

    def reproduce(self):
        if self.partner and self.partner.status == "alive" and 20 >= self.age <= 30:  # Check age for reproduction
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

        # Avoid getting near chimpanzees
        self.avoid_chimpanzee(chimpanzee_agents)

        if chimpanzee_agents:
            interactions = random.sample(chimpanzee_agents, k=min(2, len(chimpanzee_agents)))
            for agent in interactions:
                interaction_prob = self.fuzzy_logic.compute_interaction_probability(self.energy, self.health)
                if random.random() < interaction_prob:
                    self.energy = max(0, self.energy - 10)
                    self.health = max(0, self.health - 5)
                    self.social_bonding += 1  # Increase social bonding score
                    self.activity = "Interacted with chimpanzees"

    def avoid_chimpanzee(self, nearby_agents):
        """Avoid getting near chimpanzees."""
        for agent in nearby_agents:
            if isinstance(agent, ChimpanzeeAgent):
                distance = self.get_distance(agent)
                if distance < 2:  # Avoid within 2 grid steps
                    self.move_away(agent)

    def reproduce(self):
        if self.partner and self.partner.status == "alive" and 20 <= self.age <= 30:  # Check age for reproduction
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

    def hunt_prey(self):
        """Hunt prey as a group."""
        hunting_party = self.form_hunting_party()
        prey_detected = [agent for agent in self.model.schedule.agents if isinstance(agent, Prey) and agent.status == "alive"]
        
        if prey_detected:
            prey = random.choice(prey_detected)  # Choose a random prey to hunt
            self.envelop_prey(prey, hunting_party)

    def envelop_prey(self, prey, hunting_party):
        """Implement a strategy to envelop or trap the prey."""
        # Determine the area around the prey to trap it
        prey_x, prey_y = prey.position
        for agent in hunting_party:
            # Move towards the prey's position
            if agent.position[0] < prey_x:
                agent.position = (agent.position[0] + 1, agent.position[1])
            elif agent.position[0] > prey_x:
                agent.position = (agent.position[0] - 1, agent.position[1])
            
            if agent.position[1] < prey_y:
                agent.position = (agent.position[0], agent.position[1] + 1)
            elif agent.position[1] > prey_y:
                agent.position = (agent.position[0], agent.position[1] - 1)

        # Check if prey is trapped
        if all(abs(agent.position[0] - prey_x) <= 1 and abs(agent.position[1] - prey_y) <= 1 for agent in hunting_party):
            self.successful_hunt(prey, hunting_party)

    def successful_hunt(self, prey, hunting_party):
        """Handle the successful hunt outcome."""
        for agent in hunting_party:
            agent.energy += 20  # Increase energy for each member of the hunting party
            agent.hunger = max(0, agent.hunger - 10)  # Reduce hunger

        prey.status = "dead"  # The prey is now dead

# The complete code for agents.py ends here.

