# src/model.py
from datetime import datetime
import os
import pandas as pd
from mesa import Model
from mesa.time import RandomActivation
from mesa.space import MultiGrid
from mesa.datacollection import DataCollector
from agents import ChimpanzeeAgent, BonoboAgent  # Import your agent classes

class ALifeModel(Model):
    """A model with a certain number of agents."""
    def __init__(self, num_chimpanzees, num_bonobos, max_age):
        self.max_age = max_age  # Store the maximum age
        self.num_agents = num_chimpanzees + num_bonobos
        self.grid = MultiGrid(10, 10, True)
        self.schedule = RandomActivation(self)
        self.agent_id_counter = 0  # Initialize the ID counter

        # Create Chimpanzee agents
        for i in range(num_chimpanzees):
            agent = ChimpanzeeAgent(self, unique_id=self.next_id(), gender="male" if i % 2 == 0 else "female", max_age=self.max_age)
            self.schedule.add(agent)
            # Add agents to the grid
            x = self.random.randrange(self.grid.width)
            y = self.random.randrange(self.grid.height)
            self.grid.place_agent(agent, (x, y))

        # Create Bonobo agents
        for i in range(num_bonobos):
            agent = BonoboAgent(self, unique_id=self.next_id(), gender="female" if i % 2 == 0 else "male", max_age=self.max_age)
            self.schedule.add(agent)
            # Add agents to the grid
            x = self.random.randrange(self.grid.width)
            y = self.random.randrange(self.grid.height)
            self.grid.place_agent(agent, (x, y))

        # Data collector to gather statistics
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
                "Activity": "activity"  # Adding activity to data collection
            }
        )

        # Activity log collector
        self.activity_log = []  # Initialize a list to collect activity logs

    def next_id(self):
        """Generate the next unique ID for an agent."""
        self.agent_id_counter += 1
        return self.agent_id_counter

    def step(self):
        """Advance the model by one step."""
        step_number = self.schedule.time + 1  # Get the current step number (incremented for display)

        # Call each agent's step method with the current step number
        for agent in self.schedule.agents:
            agent.step(step_number)  # Pass the current step number to each agent

            # Collect activity for each agent
            self.activity_log.append({
                "Step": step_number,
                "Agent_ID": agent.unique_id,
                "Activity": agent.activity,
                "Age": agent.age,
                "Gender": agent.gender,
                "Health": agent.health,    # Log health
                "Energy": agent.energy,     # Log energy
                "Hunger": agent.hunger       # Log hunger
            })

        # Collect data after each step
        self.datacollector.collect(self)  # Collect data after each step

    def check_population(self):
        """Check if there are any living agents."""
        alive_agents = [agent for agent in self.schedule.agents if agent.status == "alive"]
        return len(alive_agents) > 0

    def generate_data(self):
        """Generate the necessary data before ending the simulation."""
        # Collect and save data
        data = self.datacollector.get_agent_vars_dataframe()
        # Save agent data
        if not data.empty:
            results_filename = 'C:/AIProject/workspace/alife-simulation/data/simulation_results.csv'
            self.save_data(data, results_filename)  # Save results to a CSV file
        else:
            print("No agent data to save.")

        # Save activity log
        self.save_activity_log()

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
            activity_log_filename = 'C:/AIProject/workspace/alife-simulation/data/activity_log.csv'
            
            # Check if the activity log file already exists and prepare to rename it
            if os.path.exists(activity_log_filename):
                timestamp = datetime.now().strftime("%d.%m_%Y-%H.%M")
                new_activity_log_filename = f"{activity_log_filename.rsplit('.', 1)[0]} - simulation_{timestamp}.csv"
                os.rename(activity_log_filename, new_activity_log_filename)
                print(f"Renamed old activity log file to: {new_activity_log_filename}")

            # Save the new activity log
            activity_log_df.to_csv(activity_log_filename, index=False)
            print("Activity log saved to activity_log.csv.")
        else:
            print("No activity log to save.")

    def run_model(self, steps):
        """Run the model for a specified number of steps."""
        for step in range(steps):
            self.step()

            # Check if the population is zero or negative
            if not self.check_population():
                print("All agents are dead. Ending simulation.")
                self.generate_data()  # Ensure data is generated before ending
                break  # Exit the loop if no agents are alive
        else:
            # If the loop completes normally, generate data
            print("Simulation completed without all agents dying.")
            self.generate_data()
