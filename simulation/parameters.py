"""
    Class for reading simulation parameters
"""
import json
import math
import os
from datetime import datetime


class Parameters(object):

    def __init__(self, path_parameters: str):
        self.PATH_PARAMETERS = path_parameters
        self.objects = {}
        self.process_roles = {}
        self.all_activities = []
        self.channels = {}
        """PATH_PARAMETERS: path of json file for others parameters. """
        self.read_metadata_file()

    def read_metadata_file(self):
        '''
        Method to read parameters from json file
        '''
        if os.path.exists(self.PATH_PARAMETERS):
            base_path = os.path.dirname(os.path.abspath(self.PATH_PARAMETERS))

            with open(self.PATH_PARAMETERS) as file:
                data = json.load(file)

                self.START_SIMULATION = self._check_default_parameters(data, 'start_simulation')

                for ob in data["objects"]:
                    obj_data = data["objects"][ob].copy()
                    
                    if "path_petrinet" in obj_data:
                        obj_data["path_petrinet"] = os.path.normpath(
                            os.path.join(base_path, obj_data["path_petrinet"])
                        )

                    self.objects[ob] = obj_data
                    
                #check configuration of each object
                for ob, obj_data in self.objects.items():
                    self._validate_object_conf(ob, obj_data)
                
                for ob, obj_data in self.objects.items():
                    self._define_roles_resources(obj_data['resource'])
                    self.all_activities += list(obj_data["resource_table"].keys())

                    channel_names = (
                        "create_channel",
                        "sync_inst_channel",
                        "sync_milestone_channel",
                        "remove_channel"
                    )

                    for channel_name in channel_names:
                        channel_rules = obj_data.get(channel_name, {})
                        if not isinstance(channel_rules, dict):
                            raise ValueError(f"{ob}.{channel_name} must be a dictionary")

                        for rule in channel_rules.values():
                            for source_activity in rule.get("trans", []):
                                previous_owner = self.channels.get(source_activity)
                                if previous_owner is not None and previous_owner != ob:
                                    raise ValueError(
                                        f"Transition '{source_activity}' is configured for "
                                        f"channels belonging to both '{previous_owner}' and '{ob}'"
                                    )
                                self.channels[source_activity] = ob
        else:
            raise ValueError('Parameter file does not exist')

    def _define_roles_resources(self, roles):
        for idx, key in enumerate(roles):
            self.process_roles[key] = [roles[key]['resources'], {'days': roles[key]['calendar']['days'],
                                                                      'hour_min': roles[key]['calendar']['hour_min'],
                                                                      'hour_max': roles[key]['calendar']['hour_max']}]

    def _check_default_parameters(self, data, type):
        if type == 'start_simulation':
            value = datetime.strptime(data['start_simulation'], '%Y-%m-%d %H:%M:%S') if type in data else datetime.now()
        elif type == 'duration_simulation':
            value = data['duration_simulation']*86400 if type in data else 31536000
        return value
    
    def _validate_object_conf(self, obj_name, obj_data):
        """Validate parameters contained in one object and their relations."""
        
        self._validate_resources(obj_name, obj_data)

        self._validate_distributions_multiple(obj_name, obj_data)
        
        self._validate_transitions(obj_name,obj_data)

        self._validate_relationships(obj_name,obj_data)
        
        self._validate_create_and_generate_channel(obj_name,obj_data)
        
            
    def _validate_distributions_multiple(self, obj_name, obj_data):
        self._validate_distribution_params(obj_data.get("interTriggerTimer"),f"{obj_name}.interTriggerTimer")

        for act, dist in obj_data.get("processing_time", {}).items():
            self._validate_distribution_params(dist,f"{obj_name}.processing_time.{act}")

        generation_rules = obj_data.get("create_and_generate_channel", {})
        if not isinstance(generation_rules, dict):
            raise ValueError(
                f"{obj_name}.create_and_generate_channel must be a dictionary"
            )

        for activity, rule in generation_rules.items():
            self._validate_distribution_params(
                rule,
                f"{obj_name}.create_and_generate_channel.{activity}",
            )
                
            
    def _validate_distribution_params(self, distribution, name):
        """Validate a distribution with 'low' and 'high' parameters."""
        if not distribution:
            return

        parameters = distribution.get("parameters", {})
        
        low = parameters.get("low")
        high = parameters.get("high")

        # Only check when both values are present
        if low is not None and high is not None and low > high:
            raise ValueError(
                f"Invalid distribution for {name}: "
                f"'low' ({low}) cannot be greater than 'high' ({high})."
            )
            
    def _validate_resources(self, obj_name, obj_data):
        resources = obj_data.get("resource", {})

        for role, data in resources.items():
            calendar = data.get("calendar", {})
            hour_min = calendar.get("hour_min")
            hour_max = calendar.get("hour_max")

            if hour_min > hour_max:
                raise ValueError(f"{obj_name}.{role}: "f"hour_min cannot be greater than hour_max")

        for activity, role in obj_data.get("resource_table", {}).items():
            if role not in resources:
                raise ValueError(f"{obj_name}.{activity}: "f"resource role '{role}' does not exist")
            
    # def _validate_transitions(self, obj_name, obj_data):

    #     current_transitions = set(obj_data.get("processing_time", {}).keys())

    #     # object_constraints
    #     for activity, constraint in obj_data.get("object_constraints", {}).items():

    #         if activity not in current_transitions:
    #             raise ValueError(f"{obj_name}: "f"constraint activity '{activity}' "f"does not exist")

    #         target_obj = constraint["obj"]

    #         if target_obj not in self.objects:
    #             raise ValueError(f"{obj_name}.{activity}: "f"referenced object '{target_obj}' does not exist")
            
    #         target_transitions = set(self.objects[target_obj].get("processing_time", {}).keys())
            
    #         for trans in constraint["trans"]:
    #             target_transitions = set(
    #                 self.objects[target_obj]
    #                 .get("processing_time", {})
    #                 .keys()
    #             )

    #             if trans not in target_transitions:
    #                 raise ValueError(f"{obj_name}.{activity}: "f"transition '{trans}' "f"does not exist in {target_obj}")
                
                
    def _validate_transitions(self, obj_name, obj_data):
        current_transitions = set(obj_data.get("processing_time", {}))
        channel_names = (
            "create_channel",
            "sync_inst_channel",
            "sync_milestone_channel",
            "remove_channel"
        )

        for channel_name in channel_names:
            channel_rules = obj_data.get(channel_name, {})
            if not isinstance(channel_rules, dict):
                raise ValueError(
                    f"{obj_name}.{channel_name} must be a dictionary"
                )

            for activity, rule in channel_rules.items():
                if activity not in current_transitions:
                    raise ValueError(
                        f"{obj_name}.{channel_name}: "
                        f"activity '{activity}' does not exist"
                    )

                target_obj = rule.get("obj")
                if target_obj not in self.objects:
                    raise ValueError(
                        f"{obj_name}.{channel_name}.{activity}: "
                        f"referenced object '{target_obj}' does not exist"
                    )

                transitions = rule.get("trans", [])
                if not isinstance(transitions, list):
                    raise ValueError(
                        f"{obj_name}.{channel_name}.{activity}.trans "
                        "must be a list"
                    )

                target_transitions = set(
                    self.objects[target_obj].get("processing_time", {})
                )
                for transition in transitions:
                    if transition not in target_transitions:
                        raise ValueError(
                            f"{obj_name}.{channel_name}.{activity}: "
                            f"transition '{transition}' does not exist in "
                            f"'{target_obj}'"
                        )
    
    
    def _validate_relationships(self, obj_name, obj_data):
        transitions = set(
            obj_data.get("processing_time", {}).keys()
        )

        for activity in obj_data.get("create_channel", {}):

            if activity not in transitions:
                raise ValueError(f"{obj_name}: "f"create_channel activity "f"'{activity}' does not exist")

        for activity in obj_data.get("remove_channel", {}):
            if activity not in transitions:
                raise ValueError(f"{obj_name}: "f"remove_channel activity " f"'{activity}' does not exist")
    
    # def _validate_task_generator(self, obj_name, obj_data):
    #     task_generator = obj_data.get("task_generator", {})

    #     # If empty, nothing to validate
    #     if not task_generator:
    #         return

    #     # If it is not a dictionary, ignore it (or raise an error if you prefer)
    #     if not isinstance(task_generator, dict):
    #         return

    #     transitions = set(obj_data.get("processing_time", {}).keys())

    #     for activity, generator in task_generator.items():
    #         # Check that the transition exists
    #         if activity not in transitions:
    #             raise ValueError(
    #                 f"{obj_name}.task_generator: "
    #                 f"transition '{activity}' does not exist."
    #             )
    #         # Check that the generated object exists
    #         generated_obj = generator.get("obj")

    #         if generated_obj not in self.objects:
    #             raise ValueError(f"{obj_name}.{activity}: "f"generated object '{generated_obj}' does not exist.")
    def _validate_create_and_generate_channel(self, obj_name, obj_data):
        generation_rules = obj_data.get("create_and_generate_channel", {})
        if not isinstance(generation_rules, dict):
            raise ValueError(
                f"{obj_name}.create_and_generate_channel must be a dictionary"
            )

        transitions = set(obj_data.get("processing_time", {}))

        for activity, generator in generation_rules.items():
            if activity not in transitions:
                raise ValueError(
                    f"{obj_name}.create_and_generate_channel: "
                    f"transition '{activity}' does not exist"
                )

            if not isinstance(generator, dict):
                raise ValueError(
                    f"{obj_name}.create_and_generate_channel.{activity} "
                    "must be a dictionary"
                )

            generated_obj = generator.get("obj")
            if generated_obj not in self.objects:
                raise ValueError(
                    f"{obj_name}.{activity}: generated object "
                    f"'{generated_obj}' does not exist"
                )