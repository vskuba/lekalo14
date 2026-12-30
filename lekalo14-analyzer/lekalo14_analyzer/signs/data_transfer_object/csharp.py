"""C# Data Transfer Object: ASP.NET Core [FromBody] request bodies and handler answers."""
from ...trees.marks import in_roots
from ._classes import DataTransferObjectBase


class DataTransferObjectSign(DataTransferObjectBase):
    BODY_MARKS = {
        'FromBody': (('Microsoft.AspNetCore.Mvc',), 'FromBody'),
    }
    ROUTE_MARKS = {'HttpGet', 'HttpPost', 'HttpPut', 'HttpDelete', 'HttpPatch'}
    ROUTE_ROOTS = ('Microsoft.AspNetCore.Mvc',)
    SERIALISER_MARKS = {
        'JsonProperty': (('Newtonsoft.Json',), 'JsonProperty'),
        'JsonPropertyName': (('System.Text.Json.Serialization',), 'JsonPropertyName'),
        'JsonIgnore': (('System.Text.Json.Serialization',), 'JsonIgnore'),
    }
    RETURN_WRAPPERS = ('Task', 'IActionResult')

    def is_controller(self, class_marks):
        return any(short == 'ApiController' and in_roots(resolved, ('Microsoft.AspNetCore.Mvc',))
                   for short, resolved in class_marks)


SIGN = DataTransferObjectSign
