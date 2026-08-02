import numpy as np
from datetime import datetime
import os
import pandas as pd
from mesa import Model
from mesa.time import RandomActivation
from mesa.space import MultiGrid
from mesa.datacollection import DataCollector
from agents import ChimpanzeeAgent, BonoboAgent
from animals import Prey
from concurrent.futures import ThreadPoolExecutor

class ALifeModel(Model):
    """A model with a certain number of agents."""
    
    def __init__(self, num_chimpanzees, num_bonobos, max_age, width=750, height=750, batch_size=10, probability=None, threshold=None):
        self.max_age = max_age
        self.num_agents = num_chimpanzees + num_bonobos + 60  # 15 of each of the 4 types of prey
        self.width = width
        self.height = height
        self.grid = MultiGrid(self.width, self.height, True)
        
        # Initialize schedule as a RandomActivation scheduler
        self.schedule = RandomActivation(self)  # Use Mesa's RandomActivation scheduler

        self.agent_id_counter = 0
        self.batch_size = batch_size  # Define the batch size for processing agents

        if probability is None:
            probability = {
                "mating": 0.07,
                "matingMax": 0.7,
                "combat": 0.4,
                "resource_search": 0.5,
                "resource_factor": 0.5,
                "resource_finding": 0.8,
                "resource_competition": 0.1,
                "engaging_in_combat": 0.33,
                "hunting": 0.6,
                "pair_with_partner": 0.5
            }
        if threshold is None:
            threshold = {
                "avoid_chimpanzee": 2,
                "avoid_bonobo": 2,
                "combat_distance": 1,
                "partner_distance": 1,
                "reproduction_age": 15,
                "mating_age": 20,
                "max_offsprings": 5,
                "social_bonding": 5,
                "hunting_party_size": 8,
                "hunger_for_hunting": 40,
                "hunger_for_resource_search": 5,
                "hunger_for_socializing": 30,
                "hunger_for_resting": 10,
                "hunger_check_for_combat": 30,
                "hunger_for_combat": 20,
                "energy_for_socializing": 30,
                "energy_for_resting": 20,
                "energy_for_combat": 30,
                "energy_for_mating": 30,
                "energy_for_hunting_party": 30,
                "energy_cost_of_interaction": 10,
                "health_cost_of_interaction": 5,
                "health_for_socializing": 80,
                "health_for_resting": 20,
                "health_for_combat": 30,
                "health_for_mating": 30,
                "combat_attempts_limit": 3,
                "hunting_attempts_limit": 3,
                "population_threshold": 20,
                "resource_iteration_limit": 5,
                "mating_age_min": 20,
                "mating_age_max": 30,
                "inc_health_restoration": 5,
                "inc_energy_restoration": 20,
                "inc_hunger_reduction": 5,
                "gain_health_from_rest": 10,
                "gain_energy_from_rest": 15,
                "gain_health_from_socializing": 5,
                "gain_energy_from_socializing": 10,
                "gain_health_from_hunting": 20,
                "gain_energy_from_hunting": 40,
                "gain_hunger_reduction_from_hunting": 30,
                "gain_energy_from_hunting_party": 20,
                "gain_health_from_hunting_party": 10,
                "gain_health_from_combat": 10,
                "gain_energy_from_combat": 15,
                "adjust_health_basedon_hunger": 60,
                "iteration_display": 500
            }
            self.probability = probability
            self.threshold = threshold

        # Create chimpanzees and bonobos
        self.create_agents(num_chimpanzees, ChimpanzeeAgent, (self.width - 1, 0), probability, threshold)
        self.create_agents(num_bonobos, BonoboAgent, (0, 0), probability, threshold)

        # Define river area
        self.river_start_y = (self.height // 2) - 3
        self.river_end_y = (self.height // 2) + 3

        # Create prey animals
        self.create_prey()

        # Data collector
        self.datacollector = DataCollector(
            agent_reporters={
                "Unique_ID": "unique_id",
                "Energy": "energy",
                "Health": "health",
                "Hunger": "hunger",
                "Age": "age",
                "Status": "status",
                "Gender": "gender",
                "NumOffsprings": "num_offsprings",
                "Parent_Male": "parent_male",
                "Parent_Female": "parent_female",
                "Partner": "partner",
            }
        )
        self.activity_log = []  # Initialize the activity log

    def next_id(self):
        """Generate the next unique ID for an agent."""
        self.agent_id_counter += 1
        return self.agent_id_counter

    def create_agents(self, num_agents, agent_class, position, probability, threshold):
        """Create agents at a specified position."""
        for i in range(num_agents):
            agent = agent_class(
                self,
                self.next_id(),
                gender="male" if i % 2 == 0 else "female",
                max_age=self.max_age,
                probability=probability,
                threshold=threshold
            )
            self.schedule.add(agent)  # Append agent to the scheduler
            self.grid.place_agent(agent, position)
            agent.position = position  # Set the agent's position attribute

    def create_prey(self):
        """Create prey animals scattered throughout the map."""
        species_list = ["bird", "deer", "warthog"]
        for species in species_list:
            for _ in range(15):
                prey = Prey(self, unique_id=self.next_id(), species=species)
                self.schedule.add(prey)  # Append prey to the scheduler
                while True:
                    x = self.random.randrange(self.width)
                    y = self.random.randrange(self.height)
                    if y < self.river_start_y or y > self.river_end_y:
                        self.grid.place_agent(prey, (x, y))
                        prey.position = (x, y)  # Set the position for prey
                        break

        for _ in range(15):
            fish = Prey(self, unique_id=self.next_id(), species="fish")
            self.schedule.add(fish)  # Append fish to the scheduler
            x = self.random.randrange(self.width)
            y = self.random.randrange(self.river_start_y, self.river_end_y + 1)
            self.grid.place_agent(fish, (x, y))
            fish.position = (x, y)  # Set the position for fish

    def step(self):
        """Advance the model by one step using batch processing."""
        agents = [agent for agent in self.schedule.agents if agent.status == "alive"]  # Get a list of only alive agents

        with ThreadPoolExecutor() as executor:
            futures = []
            for i in range(0, len(agents), self.batch_size):
                batch = agents[i:i + self.batch_size]
                futures.append(executor.submit(self.process_batch, batch))

            for future in futures:
                try:
                    future.result()
                except Exception as e:
                    print(f"Error occurred while processing a batch: {e}")

        self.datacollector.collect(self)  # Collect data after all agents have stepped

    def process_batch(self, batch):
        """Process a batch of agents."""
        step_number = self.schedule.time  # Get the current step number
        for agent in batch:
            try:
                agent.step(step_number)  # Call the step method for each agent in the batch with step_number
                current_position = agent.position  # Get the current position of the agent
                if hasattr(agent, 'activity'):
                    if agent.activity != "":
                        self.activity_log.append({
                            "Agent_ID": agent.unique_id,
                            "Activity": agent.activity,
                            "Age": agent.age,
                            "Gender": agent.gender,
                            "Health": agent.health,
                            "Energy": agent.energy,
                            "Hunger": agent.hunger,
                            "Position": current_position,
                            "Status": agent.status,
                            "Parent_Male": agent.parent_male,
                            "Parent_Female": agent.parent_female
                        })
            except Exception as e:
                print(f"Error occurred in agent {agent.unique_id}: {e}")

    def run_model(self, steps):
        """Run the model for a specified number of steps."""
        for step in range(steps):
            self.step()
            if self.check_population() == 0:
                print("All agents are dead. Ending simulation.")
                self.save_activity_log()
                self.generate_data()
                break
        else:
            print("Simulation completed without all agents dying.")

    def check_population(self):
        """Check if there are any living agents."""
        return sum([1 for agent in self.schedule.agents if isinstance(agent, (ChimpanzeeAgent, BonoboAgent)) and agent.status == "alive"])

    def generate_data(self):
        """Generate the necessary data before ending the simulation."""
        data = self.datacollector.get_agent_vars_dataframe()
        if not data.empty:
            results_filename = 'C:/AI2/simulation_results.csv'
            self.save_data(data, results_filename)

    def save_data(self, data, filename):
        """Save agent data to CSV."""
        new_filename = filename
        if os.path.exists(filename):
            timestamp = datetime.now().strftime("%d.%m_%Y-%H.%M")
            new_filename = f"{filename.rsplit('.', 1)[0]} - simulation_{timestamp}.csv"
            os.rename(filename, new_filename)
        data.to_csv(filename, index=False)  # Save results to a CSV file
        print("Data generated and saved to simulation_results.csv.")

    def save_activity_log(self):
        """Save the activity log to a CSV file."""
        if self.activity_log:
            activity_log_df = pd.DataFrame(self.activity_log)
            activity_log_filename = 'C:/AI2/activity_log.csv'
            
            if os.path.exists(activity_log_filename):
                timestamp = datetime.now().strftime("%d.%m_%Y-%H.%M")
                new_activity_log_filename = f"{activity_log_filename.rsplit('.', 1)[0]} - simulation_{timestamp}.csv"
                os.rename(activity_log_filename, new_activity_log_filename)

            activity_log_df.to_csv(activity_log_filename, index=False)  # Save the activity log to a CSV file
            print("Activity log saved to activity_log.csv.")
        else:
            print("No activity log to save.")
