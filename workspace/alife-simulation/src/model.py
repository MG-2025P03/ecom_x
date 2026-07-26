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
import random
import time

class ALifeModel(Model):
    """A model with a certain number of agents."""
    def __init__(self, num_chimpanzees, num_bonobos, max_age, width=750, height=750, batch_size=10, probability=None, threshold=None):
        self.max_age = max_age
        self.num_agents = num_chimpanzees + num_bonobos + 60  # 15 of each of the 4 types of prey
        self.width = width
        self.height = height
        self.grid = MultiGrid(self.width, self.height, True)
        self.schedule = RandomActivation(self)
        self.agent_id_counter = 0
        self.batch_size = batch_size  # Define the batch size for processing agents

        if probability is None:
            probability = {
                "mating": 0.07,                             # Probability of mating and reproduction
                "matingMax": 0.7,                           # Probability of mating and reproduction when population is within minimum
                "combat": 0.4,                              # Probability of engaging in combat
                "resource_search": 0.5,                     # Probability of successfully finding resources
                "resource_factor": 0.5,                     # Factor to adjust resource finding probability based on cooperativeness
                "resource_finding": 0.8,                    # Base probability of finding resources
                "resource_competition": 0.1,                # Probability of resource competition affecting success
                "engaging_in_combat": 0.33,                 # Probability to proceed with engaging in combat
                "hunting": 0.6,                             # Probability of successful hunting
                "pair_with_partner": 0.5                    # Probability to pair with a partner
            }
        if threshold is None:
            threshold = {
                
                "avoid_chimpanzee": 2,                      # Distance threshold to avoid chimpanzees
                "avoid_bonobo": 2,                          # Distance threshold to avoid bonobos
                "combat_distance": 1,                       # Distance threshold to avoid bonobos
                "partner_distance": 1,                      # Distance threshold to move to partner

                "reproduction_age": 15,                     # Minimum age for reproduction
                "mating_age": 20,                           # Minimum age for mating
                "max_offsprings": 5,                        # Maximum number of offsprings allowed
                "social_bonding": 5,                        # Threshold for social bonding score to trigger benefits
                "hunting_party_size": 8,                    # Maximum size of a hunting party
                
                "hunger_for_hunting": 40,                   # Minimum hunger level to trigger hunting behavior
                "hunger_for_resource_search": 5,            # Minimum hunger level to trigger resource searching
                "hunger_for_socializing": 30,               # Minimum hunger level to trigger socializing behavior
                "hunger_for_resting": 10,                   # Minimum hunger level to trigger resting behavior
                "hunger_check_for_combat": 30,              # Minimum hunger level to check for combat behavior
                "hunger_for_combat": 20,                    # Minimum hunger level to trigger combat behavior
                
                "energy_for_socializing": 30,               # Minimum energy level to trigger socializing behavior
                "energy_for_resting": 20,                   # Minimum energy level to trigger resting behavior
                "energy_for_combat": 30,                    # Minimum energy level to trigger combat behavior
                "energy_for_mating": 30,                    # Minimum energy level to trigger mating behavior
                "energy_for_hunting_party": 30,             # Minimum energy level to trigger hunting party formation
                
                "energy_cost_of_interaction": 10,           # Energy cost for social interactions
                "health_cost_of_interaction": 5,            # Health cost for social interactions

                "health_for_socializing": 80,               # Minimum health level to trigger socializing behavior
                "health_for_resting": 20,                   # Minimum health level to trigger resting behavior
                "health_for_combat": 30,                    # Minimum health level to trigger combat behavior
                "health_for_mating": 30,                    # Minimum health level to trigger mating behavior
                
                "combat_attempts_limit": 3,                 # Limit for combat attempts per step
                "hunting_attempts_limit": 3,                # Limit for hunting attempts per step
                "population_threshold": 20,                 # Minimum number of alive primates to allow hunting
                "resource_iteration_limit": 5,              # Maximum number of tries to search for resources
                
                "mating_age_min": 20,                       # Minimum age to participate in mating
                "mating_age_max": 30,                       # Maximum age to participate in mating

                "inc_health_restoration": 5,                # Incremental health restoration per step
                "inc_energy_restoration": 20,               # Incremental energy restoration per step
                "inc_hunger_reduction": 5,                  # Incremental hunger reduction per step
                "gain_health_from_rest": 10,                # Health gain from rest
                "gain_energy_from_rest": 15,                # Energy gain from rest
                "gain_health_from_socializing": 5,          # Health gain from socializing
                "gain_energy_from_socializing": 10,         # Energy gain from socializing

                "gain_health_from_hunting": 20,             # Health gain from hunting
                "gain_energy_from_hunting": 40,             # Energy gain from hunting
                "gain_hunger_reduction_from_hunting": 30,   # Hunger reduction from hunting

                "gain_energy_from_hunting_party": 20,       # Energy gain from hunting party
                "gain_health_from_hunting_party": 10,       # Health gain from hunting party
                
                "gain_health_from_combat": 10,              # Health gain from combat
                "gain_energy_from_combat": 15,              # Energy gain from combat

                "adjust_health_basedon_hunger": 60,         # adjust based on hunger

                "iteration_display":500                     # display messages every iteration
            }
            self.probability = probability
            self.threshold = threshold

        # Create arrays for agent data using NumPy
        self.agent_data = np.zeros((self.num_agents, 5))    # Example shape (num_agents, attributes)

        # Create chimpanzees and bonobos
        self.create_agents(num_chimpanzees, ChimpanzeeAgent, (self.width - 1, 0), probability, threshold)
        self.create_agents(num_bonobos, BonoboAgent, (0, 0), probability, threshold)

        # Define river area
        self.river_start_y = (self.height // 2) - 3
        self.river_end_y = (self.height // 2) + 3

        # Create prey animals
        self.create_prey()

        # Data collector
        # Correct initialization of DataCollector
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
            agent = agent_class(self, probability, threshold, unique_id=self.next_id(), gender="male" if i % 2 == 0 else "female", max_age=self.max_age)
            self.schedule.add(agent)
            self.grid.place_agent(agent, position)

    def create_prey(self):
        """Create prey animals scattered throughout the map."""
        species_list = ["bird", "deer", "warthog"]
        for species in species_list:
            for _ in range(15):
                prey = Prey(self, unique_id=self.next_id(), species=species)
                self.schedule.add(prey)
                while True:
                    x = self.random.randrange(self.width)
                    y = self.random.randrange(self.height)
                    if y < self.river_start_y or y > self.river_end_y:
                        self.grid.place_agent(prey, (x, y))
                        break

        for _ in range(15):
            fish = Prey(self, unique_id=self.next_id(), species="fish")
            self.schedule.add(fish)
            x = self.random.randrange(self.width)
            y = self.random.randrange(self.river_start_y, self.river_end_y + 1)
            self.grid.place_agent(fish, (x, y))

    def step(self, step_number, batch_time):
        """Advance the model by one step using batch processing."""
        start_time = time.time()
        # step_number = self.schedule.time + 1  # Increment the step number

        # Define batch size
        # batch_size = 10  # Define an appropriate batch size
        # agents = list(self.schedule.agents)  # Get the list of agents

        # Get a list of only alive agents
        agents = [agent for agent in self.schedule.agents if agent.status == "alive"]
        total_agents = len(agents)

        # Process agents in batches
        with ThreadPoolExecutor() as executor:
            futures = []
            for i in range(0, total_agents, self.batch_size):
                # Create a batch of agents
                batch = agents[i:i + self.batch_size]
                # Submit the batch to the executor
                futures.append(executor.submit(self.process_batch, batch, step_number))

            # Wait for all futures to complete
            for future in futures:
                try:
                    future.result()  # Get the result of the future (may raise exceptions)
                except Exception as e:
                    print(f"Error occurred while processing a batch: {e}")

        self.datacollector.collect(self)  # Collect data after all agents have stepped
        end_time = time.time()
        if step_number % self.threshold["iteration_display"] == 0:
            print(f"Step {step_number} executed in {end_time - batch_time:.2f} seconds, total primates alive: {sum([1 for agent in self.schedule.agents if isinstance(agent, (ChimpanzeeAgent, BonoboAgent)) and agent.status == 'alive'])}, total primates dead: {sum([1 for agent in self.schedule.agents if isinstance(agent, (ChimpanzeeAgent, BonoboAgent)) and agent.status == 'dead'])}")  # Print timing information

    def process_batch(self, batch, step_number):
        """Process a batch of agents."""
        for agent in batch:
            try:
                # Call the step method for each agent in the batch
                agent.step(step_number)

                #if agent.status == "alive":
                # Collect activity for each agent with their current position
                current_position = agent.position  # Get the current position of the agent
                if hasattr(agent, 'activity'):  # Check if the agent has an activity attribute
                    if self.activity != "":
                        self.activity_log.append({
                            "Step": step_number,
                            "Agent_ID": agent.unique_id,
                            "Activity": agent.activity,
                            "Age": agent.age,
                            "Gender": agent.gender,
                            "Health": agent.health,    # Log health
                            "Energy": agent.energy,     # Log energy
                            "Hunger": agent.hunger,     # Log hunger
                            "Position": current_position,  # Log position
                            "Status": agent.status,  # Log status (alive or dead)
                            "Parent_Male": agent.parent_male,  # Log parent male ID
                            "Parent_Female": agent.parent_female  # Log parent female
                            })
            except Exception as e:
                print(f"Error occurred in agent {agent.unique_id}: {e}")

    def run_model(self, steps):
        """Run the model for a specified number of steps."""
        total_start_time = time.time()
        for step in range(steps):
            if step % self.threshold["iteration_display"]  == 0:
                new_time = time.time()
            else:
                new_time = total_start_time
            self.step(step + 1, new_time)
            if self.check_population()== 0:
                print("All agents are dead. Ending simulation.")
                self.save_activity_log()  # Save the activity log before generating data
                self.generate_data()
                break
        else:
            print("Simulation completed without all agents dying.")
            # self.save_activity_log
            if self.activity_log:
                activity_log_df = pd.DataFrame(self.activity_log)
                activity_log_filename = 'C:/AI2/activity_log.csv'
                
                # Check if the activity log file already exists and prepare to rename it
                if os.path.exists(activity_log_filename):
                    timestamp = datetime.now().strftime("%d.%m_%Y-%H.%M")
                    new_activity_log_filename = f"{activity_log_filename.rsplit('.', 1)[0]} - simulation_{timestamp}.csv"
                    os.rename(activity_log_filename, new_activity_log_filename)
                    print(f"Renamed old activity log file to: {new_activity_log_filename}")
    
                # Save the new activity log
                activity_log_df.to_csv(activity_log_filename, index=False)  # Save the activity log to a CSV file
                print("Activity log saved to activity_log.csv.")
            else:
                print("No activity log to save.")
            #self.generate_data()

        total_end_time = time.time()
        print(f"Total execution time: {total_end_time - total_start_time:.2f} seconds")

    def check_population(self):
        """Check if there are any living agents."""
        return sum([1 for agent in self.schedule.agents if isinstance(agent, (ChimpanzeeAgent, BonoboAgent)) and agent.status == "alive"])

    def generate_data(self):
        """Generate the necessary data before ending the simulation."""
        data = self.datacollector.get_agent_vars_dataframe()
        if not data.empty:
            results_filename = 'C:/AI2/simulation_results.csv'
            self.save_data(data, results_filename)
        else:
            print("No agent data to save.")

    def save_data(self, data, filename):
        """Save agent data to CSV."""
        new_filename = filename
        if os.path.exists(filename):
            timestamp = datetime.now().strftime("%d.%m_%Y-%H.%M")
            new_filename = f"{filename.rsplit('.', 1)[0]} - simulation_{timestamp}.csv"
            os.rename(filename, new_filename)
            print(f"Renamed old results file to: {new_filename}")
        data.to_csv(filename, index=False)  # Save results to a CSV file
        print("Data generated and saved to simulation_results.csv.")

    def save_activity_log(self):
        """Save the activity log to a CSV file."""
        if self.activity_log:
            activity_log_df = pd.DataFrame(self.activity_log)
            activity_log_filename = 'C:/AI2/activity_log.csv'
            
            # Check if the activity log file already exists and prepare to rename it
            if os.path.exists(activity_log_filename):
                timestamp = datetime.now().strftime("%d.%m_%Y-%H.%M")
                new_activity_log_filename = f"{activity_log_filename.rsplit('.', 1)[0]} - simulation_{timestamp}.csv"
                os.rename(activity_log_filename, new_activity_log_filename)
                print(f"Renamed old activity log file to: {new_activity_log_filename}")

            # Save the new activity log
            activity_log_df.to_csv(activity_log_filename, index=False)  # Save the activity log to a CSV file
            print("Activity log saved to activity_log.csv.")
        else:
            print("No activity log to save.")
