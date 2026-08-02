from mesa import Agent
import random
from fuzzy_controller import FuzzyLogicController
from animals import Prey

class PrimateAgent(Agent):
    def __init__(self, model, probability, threshold, unique_id, gender, max_age, genotype, has_parents=False):
        

        super().__init__(unique_id, model)  # Correctly initialize the Agent
        self.age = threshold["reproduction_age"]  # Set initial age to the reproduction age threshold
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
        self.has_parents = has_parents  # Set the has_parents attribute
        self.combat_attempts = 0  # Track combat attempts
        self.hasBeenRecorded = False  # Initialize the attribute to track if death has been recorded
        self.parent_male = None  # Store the unique_id of the male parent
        self.parent_female = None  # Store the unique_id of the female parent
        self.probability = probability  # Store the probability dictionary
        self.threshold = threshold
          # Probability of mating and reproduction

    def step(self, step_number):
        self.steps_taken += 1  # Increment steps taken each time step() is called

        #if self.status == "alive":
        self.move_agent()  # Move agent and log position

        # Increment age every 12 steps
        if self.steps_taken % 12 == 0:
            self.age += 1
            
        # Activity restrictions based on age
        if self.age < 3:
            self.activity = "Still a baby"
            self.log_activity(step_number)
            return  # Offspring do not perform any activities

        if self.age < 10:
            self.activity = "Playing, resting, eating, or sleeping"
            self.log_activity(step_number)
            return  # Offspring can only play, rest, eat, or sleep

        # Increment hunger based on the presence of parents
        if self.has_parents:
            # For offsprings, increment hunger starting at age 15
            if self.age >= self.threshold["reproduction_age"]:
                self.hunger = min(100, self.hunger + 1)  # Ensure hunger does not exceed 100
        else:
            # For initial agents without parents, increment hunger starting at age 20
            if self.age >= self.threshold["mating_age"]:
                self.hunger = min(100, self.hunger + 1)  # Ensure hunger does not exceed 100

        self.adjust_health_based_on_hunger()  # Adjust health based on hunger

        # Handle reproduction for females
        # Retrieve the partner agent using the unique_id
        # Ensure partner is an ID and retrieve the partner agent from the list
        if self.partner is not None:
            partner_agent = next((agent for agent in self.model.schedule.agents if agent.unique_id == self.partner), None)
            
            # Check if partner exists and its status
            if partner_agent is None or partner_agent.status == "dead":
                self.partner = None  # Reset partner if the current partner is dead
                return None  # If partner is dead, do not allow reproduction

        if self.gender == "female" and self.energy > self.threshold["energy_for_mating"] and self.num_offsprings < self.threshold["max_offsprings"] and random.random() < self.probability["mating"]:
            partner = self.find_partner()
                
            if partner:
                distance = self.get_distance(partner)
                if distance < self.threshold["partner_distance"]:  # Avoid within the specified grid steps
                    self.move_to_partner(partner)
                self.partner = partner
                offspring = self.reproduce()
                self.log_activity(step_number)
                if offspring:
                    self.model.schedule.add(offspring)

        # New condition to rest, play, and socialize if energy > 85 and hunger <= 20
        if self.hunger <= self.threshold["hunger_for_resting"]:
            self.rest()  # Resting to regain energy
            self.activity = "Resting, playing, and socializing due to high energy and low hunger"
            return  # Skip the hunting and resource searching logic

        
        if self.check_alive_primates():
            # Check if the combat should proceed based on probability
            if random.random() < self.probability["combat"] and self.hunger >= self.threshold["hunger_for_combat"]:  # Only engage in combat if hunger is above a certain threshold
                nearby_agents = self.model.schedule.agents  # Get nearby agents
                if self.combat_attempts < self.threshold["combat_attempts_limit"]:  # Limit to 3 combat attempts per step
                    for agent in nearby_agents:
                        if agent != self and agent.status == "alive":
                            if self.get_distance(agent) < self.threshold["combat_distance"]:  # Check if the agent is within combat distance
                                if random.random() < self.probability["engaging_in_combat"]:  # Check if the agent should engage in combat
                                    self.engage_in_combat(agent)
                                    self.combat_attempts += 1
                else:
                    self.combat_attempts = 0  # Reset combat attempts for the next step
        
        self.apply_social_bonding_health_benefit()  # Apply social bonding health benefit
        
        # Enforce energy and health limits
        self.energy = max(0, min(100, self.energy))
        self.health = max(0, min(100, self.health))

        # Loop for searching for resources or hunting while hunger >= 40
        for attempt in range(self.threshold["resource_iteration_limit"]):  # Limit to 10 tries
            
            self.search_for_resources()  # Try to find resources
            if self.check_alive_primates():

                # Check if the hunt should proceed based on probability
                if random.random() < self.probability["hunting"] and self.hunger >= self.threshold["hunger_for_hunting"]:  # Only hunt if hunger is above a certain threshold
                    self.hunt_prey()  # Attempt to hunt prey if conditions are satisfied
            else:
                self.activity = "Not enough alive primates to hunt."
            
            # Check if hunger has been reduced after searching or hunting
            if self.hunger < self.threshold["hunger_check_for_combat"]:  # If hunger is below the threshold, break the loop
                break  # Exit the loop if hunger goes below 20

        self.perform_additional_activities()  # Additional activities for energy
        self.interact_with_other_agents()

        self.check_status(step_number)

    def check_alive_primates(self):
        """Check if the number of alive primate agents is greater than X."""
        alive_agents = [agent for agent in self.model.schedule.agents if isinstance(agent, (ChimpanzeeAgent, BonoboAgent)) and agent.status == "alive"]
        return len(alive_agents) > self.threshold["population_threshold"]  # Return True if more than X alive primates, else False


    def log_activity(self, step_number):
        """Log the current activity along with genome information."""
        if self.activity != "":
            activity_entry = {
                "Step": step_number,                        # Step number
                "Agent_ID": self.unique_id,                 # Unique ID
                "Activity": self.activity,                  # Activity captured during the step
                "Agent_Type": self.__class__.__name__,      # Add agent type
                "Age": self.age,                            # Age of the agent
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
            self.activity_log.append((self.steps_taken, self.position, self.activity))

    def move_agent(self):
        # Define movement direction (randomly for simplicity)
        #if self.age < 15:  # For offspring below age 15
        #    if self.partner and self.partner.status == "alive":
        #        self.position = self.partner.position  # Stay with the partner
        #else:
        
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
        if self.hunger > self.threshold["adjust_health_basedon_hunger"]:
            self.health -= 0.5 # (self.hunger - 50) * 0.5  # Health decreases as hunger increases

    def find_partner(self):
        """Find a potential partner among living primate agents."""
        alive_agents = [agent for agent in self.model.schedule.agents if agent.status == "alive" and isinstance(agent, PrimateAgent)]
        potential_partners = [agent for agent in alive_agents if agent.gender != self.gender and agent.age >= self.threshold["mating_age_min"] and agent.age <= self.threshold["mating_age_max"] and self.age >= self.threshold["mating_age_min"] and self.age <= self.threshold["mating_age_max"]]  # Age restrictions for reproduction
        return random.choice(potential_partners) if potential_partners and random.random() < self.probability["pair_with_partner"] else None

    def search_for_resources(self):
        # Increase the probability of finding resources
        if self.hunger > self.threshold["hunger_for_resource_search"]:
            found_resource = random.random() < (self.probability["resource_finding"] + self.genotype["cooperativeness"] * self.probability["resource_factor"])  # Increased success rate
            competing_agents = [agent for agent in self.model.schedule.agents if agent != self and agent.status == "alive"]
            if competing_agents:
                found_resource = found_resource and random.random() < (1 - self.probability["resource_competition"] * len(competing_agents))

            if found_resource:
                self.energy = min(100, self.energy + self.threshold["inc_energy_restoration"])  # Increase energy restoration
                self.hunger = max(0, self.hunger - self.threshold["inc_hunger_reduction"])  # Increase hunger reduction
                self.health = min(100, self.health + self.threshold["inc_health_restoration"])  # Health boost from finding resources
                self.activity = "Found resources and improved health"
            self.activity_log.append((self.steps_taken, self.position, self.activity))

    def perform_additional_activities(self):
        """Perform activities to increase energy and health."""
        if self.energy < self.threshold["energy_for_resting"]:
            self.rest()
        elif self.social_bonding > 0:
            self.socialize()
        elif self.hunger > self.threshold["hunger_for_socializing"] and self.health < self.threshold["health_for_socializing"]:  # If health is low and hunger is manageable
            self.socialize()  # Socializing can also help improve health

        self.activity_log.append((self.steps_taken, self.position, self.activity))
        self.log_activity(self.steps_taken)

    def rest(self):
        """Rest to regain energy and health."""
        energy_gain = 15  # Energy regained by resting
        health_gain = 10   # Health gained from resting
        self.energy = min(100, self.energy + self.threshold["gain_energy_from_rest"])
        self.health = min(100, self.health + self.threshold["gain_health_from_rest"])  # Gain health while resting
        self.activity = "Resting to regain energy and health"
        self.log_activity(self.steps_taken)

    def socialize(self):
        """Socialize with other agents to regain energy and health."""
        self.energy = min(100, self.energy + self.threshold["gain_energy_from_socializing"])  # Gain energy through socializing
        self.health = min(100, self.health + self.threshold["gain_health_from_socializing"])  # Gain health through socializing
        self.activity = "Socializing to regain energy and health"
        self.log_activity(self.steps_taken)

    def engage_in_combat(self, opponent):
        """Engage in combat with another agent."""
        # Check if the opponent has a probability attribute = Primate
        if hasattr(opponent, 'probability'):
            combat_result = random.random() < (self.genotype["aggressiveness"] / (self.genotype["aggressiveness"] + opponent.genotype["aggressiveness"]))
            if combat_result:
                self.winner_outcome(opponent)
                self.activity = "Won a conflict"
            else:
                self.loser_outcome(opponent)
                self.activity = "Lost a conflict"
            self.activity_log.append((self.steps_taken, self.position, self.activity))
        self.log_activity(self.steps_taken)
    def winner_outcome(self, opponent):
        """Handle outcomes for the winning agent."""
        # Gain food from the loser
        
        self.health = min(100, self.health + self.threshold["gain_health_from_hunting"])  # Gain health for winning
        self.energy = min(100, self.energy + self.threshold["gain_energy_from_hunting"])  # Gain energy from food
        self.hunger = max(0, self.hunger - self.threshold["gain_hunger_reduction_from_hunting"])  # Reduce hunger from eating
        self.activity = "Gained energy and health from eating opponent"

    def loser_outcome(self, opponent):
        """Handle outcomes for the losing agent."""
        self.health = 0  # Loser loses health
        self.energy = 0  # Loser loses more energy for the struggle
        self.hunger = 0  # Increase hunger as a penalty for losing
        self.status = "dead"  # Loser dies
        self.activity = "Died in combat"

    def check_status(self, step_number):
        """Check the status of the agent and update if dead."""
        if self.age > self.max_age:
            self.status = "dead"
            self.activity = f"{self.__class__.__name__} # exceeded age limit."
            #self.log_death_activity(step_number, "exceeded age limit.")
        elif self.energy <= 0:
            self.status = "dead"
            self.activity = f"{self.__class__.__name__} # energy was depleted."
            #self.log_death_activity(step_number, "energy depleted.")
        elif self.health <= 0:
            self.status = "dead"
            self.activity = f"{self.__class__.__name__} # died of injury/health related."
            #self.log_death_activity(step_number, "health depleted.")
        elif self.hunger >= 80:  # New condition for hunger
            self.status = "dead"
            self.activity = f"{self.__class__.__name__} # died of starvation."
            #self.log_death_activity(step_number, "self.activity = f"{self.__class__.__name__} # {self.unique_id} exceeded age limit.".")
        self.log_activity(step_number)

    def avoid(self, nearby_agents):
        """Avoid getting near chimpanzees or bonobos."""
        for agent in nearby_agents:
            if isinstance(agent, ChimpanzeeAgent) and isinstance(self, BonoboAgent):
                distance = self.get_distance(agent)
                if distance < self.threshold["avoid_chimpanzee"]:  # Avoid within the specified grid steps
                    self.move_away(agent)
            if isinstance(agent, BonoboAgent)  and isinstance(self, ChimpanzeeAgent):
                distance = self.get_distance(agent)
                if distance < self.threshold["avoid_bonobo"]:  # Avoid within the specified grid steps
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

    def move_to_partner(self, agent):
            """Move away from a nearby agent."""
            dx = self.position[0] + agent.position[0]
            dy = self.position[1] + agent.position[1]
    
            # Normalize the distance to stay within bounds
            distance = (dx ** 2 + dy ** 2) ** 0.5
            if distance > 0:
                dx /= distance
                dy /= distance
    
            # Move to the agent by a step
            new_x = max(0, min(self.model.width + 1, self.position[0] + int(dx) * 2))  # Move 2 steps
            new_y = max(0, min(self.model.height + 1, self.position[1] + int(dy) * 2))
            self.position = (new_x, new_y)

    def form_hunting_party(self):
        """Form a hunting party with nearby agents."""
        # Prevent forming a hunting party if hunger < 40
        if self.hunger < self.threshold["hunger_for_hunting"]:
            return []  # No hunting party formed

        nearby_agents = [agent for agent in self.model.schedule.agents if agent.status == "alive" and agent != self]
        
        # Determine the maximum size for the hunting party
        max_party_size = min(len(nearby_agents), self.threshold["hunting_party_size"])  # Limit to the specified hunting party size or the number of available agents
        
        if max_party_size == 0:
            return []  # No agents available to form a party

        # Randomly choose a number between 1 and max_party_size
        party_size = random.randint(1, max_party_size)  # Ensure at least 1 agent is chosen
        hunting_party = random.sample(nearby_agents, k=party_size)  # Form the hunting party

        return hunting_party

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
            agent.energy += self.threshold["gain_energy_from_hunting_party"]  # Increase energy for each member of the hunting party
            agent.hunger = max(0, agent.hunger - self.threshold["gain_hunger_reduction_from_hunting"])  # Reduce hunger

        prey.status = "dead"  # The prey is now dead

         # Log the activity for the prey itself
        prey.activity = "Killed by a Primate during a hunt "  # Update the last log entry for the prey
        prey.log_activity(self.steps_taken)  # Log the death activity for the prey

    def reproduce(self):
            # Check if both parents are alive before allowing reproduction
            # if self.status == "dead" and self.partner.status == "dead":
            #     return None  # If both parents are dead, do not allow reproduction
            if self.partner and self.partner.status == "alive" and (self.age >= self.threshold["mating_age_min"] and self.age <= self.threshold["mating_age_max"]) and (self.partner.age >= self.threshold["mating_age_min"] and self.partner.age <= self.threshold["mating_age_max"]):  # Age restrictions for reproduction
                    
                # Proceed with reproduction if both parents are alive
                offspring_genotype = self.genotype.copy()  # Copy the genotype for the offspring
                if self.check_population()>100:
                    random_prob = self.probability["mating"]
                else:
                    random_prob = self.probability["matingMax"]

                if random.random() < random_prob:
                    offspring_genotype["aggressiveness"] += random.uniform(-0.1, 0.1)
                    offspring_genotype["dominance"] += random.uniform(-0.1, 0.1)
                    offspring_genotype["cooperativeness"] += random.uniform(-0.1, 0.1)
    
                offspring_gender = random.choice(["male", "female"])
                if isinstance(self, ChimpanzeeAgent):
                    offspring = ChimpanzeeAgent(self.model, self.probability, self.threshold, unique_id=self.model.next_id(), gender=offspring_gender, max_age=self.max_age)

                if isinstance(self, BonoboAgent):
                    offspring = BonoboAgent(self.model, self.probability, self.threshold, unique_id=self.model.next_id(), gender=offspring_gender, max_age=self.max_age)
                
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
                self.activity_log.append((self.steps_taken, self.position, self.activity))
                return offspring

    def check_population(self):
        """Check if there are any living agents."""
        return sum([1 for agent in self.model.schedule.agents if isinstance(agent, (ChimpanzeeAgent, BonoboAgent)) and agent.status == "alive"])
    
    
    def log_death_activity(self, step_number, reason):
        """Log the death activity for the agent."""
        # Check if the agent's death has already been recorded
        if not self.hasBeenRecorded:
            self.hasBeenRecorded = True  # Set the flag to indicate death has been logged
            self.activity_log.append({
                "Step": step_number,
                "Agent_ID": self.unique_id,
                "Activity": "Died",
                "Reason": reason,
                "Age": self.age,
                "Gender": self.gender,
                "Health": self.health,    # Log health at time of death
                "Energy": self.energy,     # Log energy at time of death
                "Hunger": self.hunger,     # Log hunger at time of death
                "Position": self.position   # Log position at time of death
            })
        self.hasBeenRecorded = True  # Ensure the flag is set to prevent duplicate logging

class ChimpanzeeAgent(Agent):
    def __init__(self, model, unique_id, gender, max_age, probability, threshold):
        super().__init__(unique_id, model)  # Correctly initialize the Agent
        self.gender = gender
        self.max_age = max_age
        self.probability = probability
        self.threshold = threshold
        self.status = "alive"  # Set initial status
        self.activity = ""  # Initialize activity
        self.energy = 100  # Example starting energy
        self.health = 100  # Example starting health
        self.hunger = 0  # Example starting hunger
        self.age = 0  # Initialize age
        self.position = None  # Initialize position as None

    def step(self, step_number):
        pass

    def interact_with_other_agents(self):
        self.interact_with_bonobo_agents()
        self.log_activity(self.steps_taken)

    def interact_with_bonobo_agents(self):
        # Interaction restriction based on age
        if self.age < 15:
            return  # Do not interact if under 20

        alive_agents = [agent for agent in self.model.schedule.agents if agent.status == "alive"]
        bonobo_agents = [agent for agent in alive_agents if isinstance(agent, BonoboAgent)]

        # Avoid getting near bonobos
        self.avoid(bonobo_agents)

        if bonobo_agents:
            interactions = random.sample(bonobo_agents, k=min(2, len(bonobo_agents)))
            for agent in interactions:
                interaction_prob = self.fuzzy_logic.compute_interaction_probability(self.energy, self.health)
                if random.random() < interaction_prob:
                    self.energy = max(0, self.energy - self.threshold["energy_cost_of_interaction"])  # Decrease energy due to interaction
                    self.health = max(0, self.health - self.threshold["health_cost_of_interaction"])  # Decrease health due to interaction
                    self.social_bonding += 1  # Increase social bonding score
                    self.activity = "Interacted with bonobos"


class BonoboAgent(Agent):
    def __init__(self, model, unique_id, gender, max_age, probability, threshold):
        super().__init__(unique_id, model)  # Correctly initialize the Agent
        self.gender = gender
        self.max_age = max_age
        self.probability = probability
        self.threshold = threshold
        self.status = "alive"  # Set initial status
        self.activity = ""  # Initialize activity
        self.energy = 100  # Example starting energy
        self.health = 100  # Example starting health
        self.hunger = 0  # Example starting hunger
        self.age = 0  # Initialize age
        self.position = None  # Initialize position as None

    def step(self, step_number):
        pass

    def interact_with_other_agents(self):
        self.interact_with_chimpanzee_agents()
        self.log_activity(self.steps_taken)

    def interact_with_chimpanzee_agents(self):
        # Interaction restriction based on age
        if self.age < self.threshold["mating_age"]:  # Assuming interaction_age is defined in threshold
            return  # Do not interact if under 20

        alive_agents = [agent for agent in self.model.schedule.agents if agent.status == "alive"]
        chimpanzee_agents = [agent for agent in alive_agents if isinstance(agent, ChimpanzeeAgent)]

        # Avoid getting near chimpanzees
        self.avoid(chimpanzee_agents)

        if chimpanzee_agents:
            interactions = random.sample(chimpanzee_agents, k=min(2, len(chimpanzee_agents)))
            for agent in interactions:
                interaction_prob = self.fuzzy_logic.compute_interaction_probability(self.energy, self.health)
                if random.random() < interaction_prob:
                    self.energy = max(0, self.energy - self.threshold["energy_cost_of_interaction"])  # Decrease energy due to interaction
                    self.health = max(0, self.health - self.threshold["health_cost_of_interaction"])
                    self.social_bonding += 1  # Increase social bonding score
                    self.activity = "Interacted with chimpanzees"

# The complete code for agents.py ends here.

